"""The mark that says a dataset's evidence may have moved, and the digest it stands for.

A stored answer is found through the mark, so the one failure that matters is a digest that moved
under a mark that did not. The raw statements below stand for any writer, a service or not.
"""

from __future__ import annotations

import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any, Final, cast
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, event
from tests.fixtures.store_reads import executed_statements
from tests.kernel.test_annotation_conformance import Fixture, _valid
from tests.kernel.test_curation_view_storage import _before, _schema, _upgraded

from visionset.kernel.adapters import SqliteMetadataStore
from visionset.kernel.adapters._tables import EVIDENCE_MARK_TRIGGERS
from visionset.kernel.adapters.revision_runner import packaged_chain
from visionset.kernel.domain import (
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    Annotation,
    AnnotationJob,
    AnnotationJobState,
    Asset,
    AssetDepth,
    AssetProgress,
    Batch,
    BatchState,
    BboxGeometry,
    Dataset,
    DatasetMember,
    DepthOrigin,
    FrameOccurrence,
    InferenceProvenance,
    ModelCapability,
    Project,
    Source,
    SourceKind,
    Task,
    TaskGroup,
)
from visionset.kernel.errors import VisionSetError
from visionset.kernel.services import WorkspaceService
from visionset.kernel.services._scope_evidence import EVIDENCE_VERSION, Evidence, ScopeEvidence

_REVISION = "e8a2c5d7f014"

#: Read with a dataset's evidence and watched by no trigger, each with why that is safe.
_EXEMPT: Final = {
    "sqlite_master": "read once to open the snapshot; it holds no row of the dataset",
    "dataset_evidence_mark": "the mark itself",
    "project": "read to check the dataset is this workspace's; losing it takes the dataset",
    "asset_depth": "whether an asset has a depth map; loaded with the asset and not digested",
    "inference_provenance": "how a model made a label; loaded with the label and not digested",
}

#: The digest of :func:`_populate`'s dataset, by the version that composed it.
_GOLDEN: Final = {2: "a07baf7f5ebaab8260ab8a97b6810e53525da832ec114acf57c3009073922c2f"}


def _id(number: int) -> UUID:
    return UUID(int=number)


DATASET, OTHER_DATASET = _id(0x11), _id(0x12)
SOURCE = _id(0x21)
#: Members of the first dataset: two labels, two model labels, reviewed empty, untouched, and
#: one a deleted batch emptied and a completed one settled as empty afterwards.
LABELED, SUGGESTED, EMPTY, UNTOUCHED, SETTLED = (_id(0x30 + n) for n in range(5))
#: In the first project and no dataset, and in the other project's dataset.
LOOSE, FOREIGN = _id(0x38), _id(0x39)
BATCH, OTHER_BATCH, CLOSED_BATCH, GONE_BATCH = (_id(0x41 + n) for n in range(4))
GROUP, OTHER_GROUP, CLOSED_GROUP = (_id(0x51 + n) for n in range(3))
JOB, SECOND_JOB, OTHER_JOB, CLOSED_JOB = (_id(0x61 + n) for n in range(4))


def _label(number: int, asset_id: UUID, **over: Any) -> Annotation:
    fields: dict[str, Any] = {
        "id": _id(0x70 + number),
        "asset_id": asset_id,
        "label_class": "sign",
        "schema_version": 1,
        "geometry": BboxGeometry(x=1.0 + number, y=2.0, width=5.0, height=4.0),
        "attributes": {"tier": "a"},
        "provenance": "human",
        "job_id": JOB,
    }
    return Annotation(**(fields | over))


def _populate(root: Path) -> WorkspaceService:
    """Two projects written with fixed ids, holding every kind of row the evidence reads."""
    workspace = WorkspaceService.init(root)
    model = {
        "provenance": "model",
        "model_ref": "m@1",
        "inference": InferenceProvenance(model_id="m", model_revision="1"),
    }
    with workspace.unit_of_work() as uow:
        (home,) = uow.workspaces.list()
        for number, dataset_id in ((1, DATASET), (2, OTHER_DATASET)):
            uow.projects.add(Project(id=_id(number), workspace_id=home.id, name=f"p{number}"))
            uow.datasets.add(Dataset(id=dataset_id, project_id=_id(number), name="trunk"))
        for source, locator in ((SOURCE, "/in"), (_id(0x22), "/other")):
            uow.sources.add(
                Source(
                    id=source,
                    project_id=_id(1),
                    kind=SourceKind.IMAGE_DIRECTORY,
                    locator=locator,
                )
            )
        members = (LABELED, SUGGESTED, EMPTY, UNTOUCHED, SETTLED)
        for place, asset_id in enumerate((*members, LOOSE, FOREIGN)):
            uow.assets.add(
                Asset(
                    id=asset_id,
                    project_id=_id(2 if asset_id == FOREIGN else 1),
                    content_hash=workspace.blob_store.put(BytesIO(b"asset %d" % place)),
                    uri=f"{place}.png",
                    width=None if asset_id == UNTOUCHED else 64 + place,
                    height=None if asset_id == UNTOUCHED else 48,
                    format=None if asset_id == UNTOUCHED else "png",
                    source_id=SOURCE,
                    frame_index=place if asset_id == LABELED else None,
                    frame_timestamp=float(place) if asset_id == LABELED else None,
                )
            )
        uow.asset_depths.put(
            AssetDepth(
                asset_id=LABELED,
                content_hash=workspace.blob_store.put(BytesIO(b"depth")),
                width=64,
                height=48,
                valid_pixel_count=1,
                min_depth_m=1.0,
                max_depth_m=2.0,
                origin=DepthOrigin.MEASURED,
                created_at=datetime(2026, 1, 1, tzinfo=UTC),
            )
        )
        for asset_id in (*members, FOREIGN):
            uow.dataset_members.add(
                DatasetMember(
                    id=_id(0x100 + asset_id.int),
                    dataset_id=OTHER_DATASET if asset_id == FOREIGN else DATASET,
                    asset_id=asset_id,
                )
            )
        for project, batch, group, state in (
            (1, BATCH, GROUP, BatchState.IN_ANNOTATION),
            (2, OTHER_BATCH, OTHER_GROUP, BatchState.IN_ANNOTATION),
            (1, CLOSED_BATCH, CLOSED_GROUP, BatchState.COMPLETED),
        ):
            uow.batches.add(Batch(id=batch, project_id=_id(project), name="b", state=state))
            uow.task_groups.add(TaskGroup(id=group, batch_id=batch, name="g"))
        annotated = AssetProgress.ANNOTATED
        for job_id, group, progress in (
            (
                JOB,
                GROUP,
                {
                    LABELED: annotated,
                    SUGGESTED: AssetProgress.PRE_LABELED,
                    EMPTY: annotated,
                    UNTOUCHED: AssetProgress.UNANNOTATED,
                    LOOSE: annotated,
                },
            ),
            (SECOND_JOB, GROUP, {SUGGESTED: annotated, SETTLED: AssetProgress.SKIPPED}),
            (CLOSED_JOB, CLOSED_GROUP, {SETTLED: annotated}),
            (OTHER_JOB, OTHER_GROUP, {FOREIGN: annotated}),
        ):
            uow.annotation_jobs.add(
                AnnotationJob(
                    id=job_id,
                    task_group_id=group,
                    state=AnnotationJobState.IN_PROGRESS,
                    progress=progress,
                )
            )
        uow.annotations.add_many(
            [
                _label(0, LABELED),
                _label(1, LABELED, provenance="import", job_id=None, label_class="lane"),
                _label(2, SUGGESTED, confidence=0.5, **model),
                _label(3, SUGGESTED, confidence=0.25, job_id=SECOND_JOB, **model),
                _label(4, LOOSE),
                _label(5, FOREIGN, job_id=OTHER_JOB),
            ]
        )
        for place, asset_id in enumerate((LABELED, LABELED, LOOSE)):
            uow.frame_occurrences.add(
                FrameOccurrence(
                    id=_id(0x80 + place),
                    source_id=SOURCE,
                    position=2 * place,
                    timestamp=float(place),
                    asset_id=asset_id,
                )
            )
        for job_id, progress, at in (
            (CLOSED_JOB, annotated, datetime(2026, 1, 1, 12, tzinfo=UTC)),
            (SECOND_JOB, AssetProgress.SKIPPED, datetime(2026, 1, 1, 18, tzinfo=UTC)),
        ):
            uow.set_asset_progress(
                job_id, SETTLED, expected=progress, progress=progress, touched_at=at
            )
    with closing(sqlite3.connect(root / "visionset.db")) as raw, raw:
        raw.execute(
            "UPDATE annotation_job_asset SET began_labeled = 1 WHERE job_id = ?", (CLOSED_JOB.hex,)
        )
        raw.execute(
            "INSERT INTO worked_in_deleted_batch VALUES (?, ?, 'gone', ?)",
            (SETTLED.hex, GONE_BATCH.hex, "2026-01-01T00:00:00+00:00"),
        )
    return workspace


class World:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.workspace = _populate(root)
        self.raw = sqlite3.connect(root / "visionset.db", isolation_level=None)
        self.raw.execute("PRAGMA foreign_keys = ON")

    def close(self) -> None:
        self.raw.close()
        self.workspace.close()

    def evidence(self) -> Evidence:
        scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=DATASET)
        return ScopeEvidence(self.workspace).of(scope)

    def marks(self) -> tuple[str | None, str | None]:
        with self.workspace.unit_of_work() as uow:
            return uow.evidence_mark(DATASET), uow.evidence_mark(OTHER_DATASET)

    def moved_by(self, *statements: str) -> tuple[bool, bool]:
        """Whether the first dataset's mark, and the other's, moved."""
        before = self.marks()
        for statement in statements:
            assert self.raw.execute(statement).rowcount != 0, f"changed nothing: {statement}"
        after = self.marks()
        return before[0] != after[0], before[1] != after[1]


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path / "ws")
    yield made
    made.close()


# --- the digest ---------------------------------------------------------------------------------


def test_the_digest_is_composed_as_its_version_says(world: World) -> None:
    assert {EVIDENCE_VERSION: world.evidence().revision} == _GOLDEN, (
        "the evidence digest is composed differently: raise EVIDENCE_VERSION and record the new "
        "digest here, or answers stored under the old one are found for the new"
    )


# --- nothing the digest depends on is unwatched -------------------------------------------------


def _tables_read(world: World) -> set[str]:
    """The tables SQLite reads for one evidence read, as its own authorizer names them."""
    engine = cast(SqliteMetadataStore, world.workspace.metadata_store).engine
    read: set[str] = set()

    def authorize(action: int, first: str | None, *_: object) -> int:
        if action == sqlite3.SQLITE_READ and first is not None:
            read.add(first)
        return sqlite3.SQLITE_OK

    def watch(driver: Any, *_: object) -> None:
        driver.set_authorizer(authorize)

    def unwatch(driver: Any, *_: object) -> None:
        driver.set_authorizer(None)

    event.listen(engine, "checkout", watch)
    event.listen(engine, "checkin", unwatch)
    try:
        world.evidence()
    finally:
        event.remove(engine, "checkout", watch)
        event.remove(engine, "checkin", unwatch)
    return read


def test_every_table_the_evidence_reads_moves_the_mark_or_says_why_not(world: World) -> None:
    watched = {
        table
        for (table,) in world.raw.execute("SELECT tbl_name FROM sqlite_master WHERE type='trigger'")
    }
    unwatched = _tables_read(world) - watched
    assert unwatched == set(_EXEMPT), (
        "a table the evidence reads needs a trigger that moves the mark, or a reason in _EXEMPT"
    )


#: Values worth trying where one made from the column's type would not read back.
_VALUES: Final[dict[tuple[str, str], list[Any]]] = {
    ("annotation", "attributes"): ['{"tier": "b"}'],
    ("annotation", "geometry"): [
        '{"type": "bbox", "x": 9.0, "y": 9.0, "width": 3.0, "height": 3.0}'
    ],
    ("annotation", "job_id"): [JOB.hex, SECOND_JOB.hex],
    ("annotation", "provenance"): ["human", "import", "model"],
    ("annotation_job", "state"): list(AnnotationJobState),
    ("annotation_job_asset", "progress"): list(AssetProgress),
    ("asset", "content_hash"): ["f" * 64],
    ("asset", "format"): ["jpeg"],
    ("asset", "modality"): ["point_cloud"],
    ("asset", "thumbnail_hash"): ["f" * 64],
    ("batch", "state"): list(BatchState),
    ("inference_provenance", "components"): ["[]"],
    ("inference_provenance", "prompt"): list(ModelCapability),
    ("inference_provenance", "task"): list(Task),
}

#: Columns no value of which reads back unless something else changes with it.
_UNREADABLE_ALONE: Final = {
    ("asset", "modality"): "goes with the scan's metadata; see 'asset modality' below",
    ("inference_provenance", "id"): "derived from the record, which labels name by it",
}

#: What the digest covers today, so a sweep whose values stopped having an effect is noticed.
_DIGESTED: Final = {
    *(("annotation", c) for c in ("asset_id", "attributes", "confidence", "geometry", "id")),
    *(("annotation", c) for c in ("job_id", "label_class", "provenance", "schema_version")),
    ("annotation_job_asset", "asset_id"),
    ("annotation_job_asset", "job_id"),
    ("annotation_job_asset", "progress"),
    ("annotation_job_asset", "began_labeled"),
    ("annotation_job_asset", "touched_at"),
    ("annotation_job", "task_group_id"),
    ("task_group", "batch_id"),
    ("batch", "state"),
    ("worked_in_deleted_batch", "asset_id"),
    ("worked_in_deleted_batch", "touched_at"),
    *(("asset", c) for c in ("content_hash", "height", "width")),
    ("dataset_member", "asset_id"),
    ("dataset_member", "dataset_id"),
    ("frame_occurrence", "asset_id"),
    ("frame_occurrence", "id"),
}


def _candidates(raw: sqlite3.Connection, table: str, column: str, kind: str, held: Any) -> set[Any]:
    parents = {row[3]: (row[2], row[4]) for row in raw.execute(f"PRAGMA foreign_key_list({table})")}
    found: set[Any] = {None, *map(str, _VALUES.get((table, column), ()))}
    if column in parents:
        parent, key = parents[column]
        found |= {uuid4().hex, *(v for (v,) in raw.execute(f"SELECT {key} FROM {parent}"))}
    elif kind.startswith("CHAR"):
        found |= {uuid4().hex}
    elif kind == "INTEGER":
        found |= {(held or 0) + 1}
    elif kind == "FLOAT":
        found |= {(held or 0.0) + 0.125}
    else:
        found |= {f"{held or ''}x", "2026-01-02T03:04:05+00:00"}
    return found - {held}


def _member_rows(raw: sqlite3.Connection, table: str, column: str) -> list[tuple[int, Any]]:
    """The rows the first dataset's evidence reaches, where the table names an asset."""
    columns = {row[1] for row in raw.execute(f"PRAGMA table_info({table})")}
    owner = "id" if table == "asset" else "asset_id" if "asset_id" in columns else None
    members = f"(SELECT asset_id FROM dataset_member WHERE dataset_id = '{DATASET.hex}')"
    where = f" WHERE {owner} IN {members}" if owner else ""
    return raw.execute(f"SELECT rowid, {column} FROM {table}{where}").fetchall()


def _effects(world: World, table: str, column: str, kind: str) -> Iterator[str]:
    """What each value tried in the column did, one row at a time and undone after."""
    change = f"UPDATE {table} SET {column} = ? WHERE rowid = ?"
    for rowid, held in _member_rows(world.raw, table, column):
        for value in _candidates(world.raw, table, column, kind, held):
            before = world.evidence()
            try:
                world.raw.execute(change, (value, rowid))
            except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
                yield "impossible" if "FOREIGN KEY" in str(exc) else "invalid"
                continue
            try:
                after = world.evidence()
            except (VisionSetError, ValueError):
                yield "invalid"
            else:
                digest, mark = after.revision != before.revision, after.mark != before.mark
                yield "stale" if digest and not mark else "moved" if digest else "nothing"
            world.raw.execute(change, (held, rowid))


def test_no_column_the_evidence_reads_moves_the_digest_and_not_the_mark(world: World) -> None:
    effects = {
        (table, column): set(_effects(world, table, column, kind))
        for table in sorted(_tables_read(world) - {"sqlite_master", "dataset_evidence_mark"})
        for _, column, kind, *_ in world.raw.execute(f"PRAGMA table_info({table})").fetchall()
    }
    stale = {where for where, found in effects.items() if "stale" in found}
    assert not stale, "these columns move the digest and no trigger moves the mark for them"
    untried = {where for where, found in effects.items() if found <= {"invalid"}}
    assert untried == _UNREADABLE_ALONE.keys(), (
        "no value tried in these columns reads back: add one to _VALUES"
    )
    assert {where for where, found in effects.items() if "moved" in found} >= _DIGESTED, (
        "the values tried no longer move what the digest covers"
    )


# --- what moves a mark --------------------------------------------------------------------------

_NEW_LABEL = (
    "INSERT INTO annotation SELECT '{new}', '{asset}', label_class, schema_version, geometry, "
    "provenance, model_ref, confidence, attributes, job_id, inference_id, derivation "
    f"FROM annotation WHERE id = '{_id(0x70).hex}'"
)
_FIRST_LABEL = f"WHERE id = '{_id(0x70).hex}'"
_FIRST_OCCURRENCE = f"WHERE id = '{_id(0x80).hex}'"
_FIRST_PROGRESS = f"WHERE job_id = '{JOB.hex}' AND asset_id = '{LABELED.hex}'"
_FIRST_MEMBER = f"WHERE asset_id = '{LABELED.hex}'"


def _member(dataset: UUID, asset: UUID) -> str:
    return (
        "INSERT INTO dataset_member (id, dataset_id, asset_id) "
        f"VALUES ('{uuid4().hex}', '{dataset.hex}', '{asset.hex}')"
    )


def _progress(job: UUID, asset: UUID) -> str:
    return (
        "INSERT INTO annotation_job_asset (job_id, asset_id, progress) "
        f"VALUES ('{job.hex}', '{asset.hex}', 'annotated')"
    )


def _occurrence(asset: UUID) -> str:
    return (
        "INSERT INTO frame_occurrence (id, source_id, position, asset_id) "
        f"VALUES ('{uuid4().hex}', '{SOURCE.hex}', 9, '{asset.hex}')"
    )


_MOVING: Final = {
    "member insert": _member(DATASET, LOOSE),
    "member update": f"UPDATE dataset_member SET asset_id = '{LOOSE.hex}' {_FIRST_MEMBER}",
    "member delete": f"DELETE FROM dataset_member {_FIRST_MEMBER}",
    "asset update": f"UPDATE asset SET width = 5 WHERE id = '{LABELED.hex}'",
    "asset modality": f"UPDATE asset SET modality = 'point_cloud' WHERE id = '{LABELED.hex}'",
    "asset delete": f"DELETE FROM asset WHERE id = '{LABELED.hex}'",
    "label insert": _NEW_LABEL.format(new=_id(0x7F).hex, asset=LABELED.hex),
    "label update": f"UPDATE annotation SET label_class = 'x' {_FIRST_LABEL}",
    "label upsert": (
        _NEW_LABEL.format(new=_id(0x70).hex, asset=LABELED.hex)
        + " ON CONFLICT (id) DO UPDATE SET label_class = 'x'"
    ),
    "label delete": f"DELETE FROM annotation {_FIRST_LABEL}",
    "progress insert": _progress(SECOND_JOB, LABELED),
    "progress update": f"UPDATE annotation_job_asset SET progress = 'skipped' {_FIRST_PROGRESS}",
    "progress delete": f"DELETE FROM annotation_job_asset {_FIRST_PROGRESS}",
    "progress touched": "UPDATE annotation_job_asset SET touched_at = 'x' " + _FIRST_PROGRESS,
    "deleted batch insert": (
        f"INSERT INTO worked_in_deleted_batch VALUES ('{EMPTY.hex}', '{uuid4().hex}', 'b', 'x')"
    ),
    "deleted batch update": "UPDATE worked_in_deleted_batch SET touched_at = 'x'",
    "deleted batch delete": "DELETE FROM worked_in_deleted_batch",
    "batch completed": f"UPDATE batch SET state = 'completed' WHERE id = '{BATCH.hex}'",
    "group moved": (
        f"UPDATE task_group SET batch_id = '{CLOSED_BATCH.hex}' WHERE id = '{GROUP.hex}'"
    ),
    "job moved": (
        f"UPDATE annotation_job SET task_group_id = '{CLOSED_GROUP.hex}' WHERE id = '{JOB.hex}'"
    ),
    "occurrence insert": _occurrence(LABELED),
    "occurrence update": f"UPDATE frame_occurrence SET position = 9 {_FIRST_OCCURRENCE}",
    "occurrence delete": f"DELETE FROM frame_occurrence {_FIRST_OCCURRENCE}",
    "job delete": f"DELETE FROM annotation_job WHERE id = '{JOB.hex}'",
    "group delete": f"DELETE FROM task_group WHERE id = '{GROUP.hex}'",
    "batch delete": f"DELETE FROM batch WHERE id = '{BATCH.hex}'",
    "source delete": f"DELETE FROM source WHERE id = '{SOURCE.hex}'",
    "project delete": f"DELETE FROM project WHERE id = '{_id(1).hex}'",
}


@pytest.mark.parametrize("statement", _MOVING.values(), ids=_MOVING.keys())
def test_a_write_moves_the_mark_of_the_dataset_it_reaches_and_no_other(
    world: World, statement: str
) -> None:
    assert world.moved_by(statement) == (True, False)


_BOTH: Final = {
    "every label updated": "UPDATE annotation SET label_class = 'x'",
    "every label deleted": "DELETE FROM annotation",
    "every progress updated": "UPDATE annotation_job_asset SET progress = 'skipped'",
    "a label moves": f"UPDATE annotation SET asset_id = '{FOREIGN.hex}' {_FIRST_LABEL}",
    "progress moves": (
        f"UPDATE annotation_job_asset SET asset_id = '{FOREIGN.hex}' {_FIRST_PROGRESS}"
    ),
    "an occurrence moves": (
        f"UPDATE frame_occurrence SET asset_id = '{FOREIGN.hex}' {_FIRST_OCCURRENCE}"
    ),
    "a member moves": f"UPDATE dataset_member SET dataset_id = '{OTHER_DATASET.hex}' "
    + _FIRST_MEMBER,
}


@pytest.mark.parametrize("statement", _BOTH.values(), ids=_BOTH.keys())
def test_a_write_over_two_datasets_moves_both_marks(world: World, statement: str) -> None:
    assert world.moved_by(statement) == (True, True)


def test_a_row_moved_in_from_an_asset_in_no_dataset_moves_the_mark(world: World) -> None:
    loose = f"UPDATE {{}} SET asset_id = '{LABELED.hex}' WHERE asset_id = '{LOOSE.hex}'"
    assert world.moved_by(loose.format("annotation")) == (True, False)
    assert world.moved_by(loose.format("frame_occurrence")) == (True, False)


_STILL: Final = {
    "a label on a loose asset": _NEW_LABEL.format(new=_id(0x7F).hex, asset=LOOSE.hex),
    "a loose asset's progress": (
        f"UPDATE annotation_job_asset SET progress = 'skipped' WHERE asset_id = '{LOOSE.hex}'"
    ),
    "a loose asset's occurrence": _occurrence(LOOSE),
    "a loose asset resized": f"UPDATE asset SET width = 5 WHERE id = '{LOOSE.hex}'",
    "a loose asset deleted": f"DELETE FROM asset WHERE id = '{LOOSE.hex}'",
    "a member's thumbnail": f"UPDATE asset SET thumbnail_hash = 'x' WHERE id = '{LABELED.hex}'",
    "a batch still not completed": f"UPDATE batch SET state = 'approved' WHERE id = '{BATCH.hex}'",
    "a batch renamed": "UPDATE batch SET name = 'x'",
    "a job finished": "UPDATE annotation_job SET state = 'completed'",
}


@pytest.mark.parametrize("statement", _STILL.values(), ids=_STILL.keys())
def test_a_write_no_digest_reads_moves_no_mark(world: World, statement: str) -> None:
    assert world.moved_by(statement) == (False, False)


def test_a_write_during_the_read_never_pairs_a_mark_with_another_digest(world: World) -> None:
    """Committed by another connection after each statement of the read in turn."""

    def read() -> tuple[str | None, str]:
        evidence = world.evidence()
        return evidence.mark, evidence.revision

    relabel = f"UPDATE annotation SET label_class = 'class {{}}' {_FIRST_LABEL}"
    with executed_statements() as statements:
        read()
    for moment in range(len(statements)):
        before, seen = read(), 0

        def write(*_: Any, at: int = moment) -> None:
            nonlocal seen
            if seen == at:
                world.raw.execute(relabel.format(at))
            seen += 1

        event.listen(Engine, "after_cursor_execute", write)
        try:
            found = read()
        finally:
            event.remove(Engine, "after_cursor_execute", write)
        after = read()
        assert before[0] != after[0] and before[1] != after[1]
        assert found in (before, after), statements[moment]


def test_another_projects_dataset_moves_its_own_mark_only(world: World) -> None:
    label = _NEW_LABEL.format(new=_id(0x7F).hex, asset=FOREIGN.hex)
    assert world.moved_by(label) == (False, True)
    assert world.moved_by(f"DELETE FROM project WHERE id = '{_id(2).hex}'") == (False, True)
    assert world.marks()[1] is None


def test_a_rolled_back_write_leaves_the_mark(world: World) -> None:
    before = world.marks()
    with pytest.raises(RuntimeError, match="undo"), world.workspace.unit_of_work() as uow:
        uow.annotations.add(_label(9, LABELED))
        assert uow.evidence_mark(DATASET) != before[0]
        raise RuntimeError("undo")
    assert world.marks() == before


def test_a_dataset_is_marked_from_its_first_moment_and_never_as_an_earlier_one(
    world: World,
) -> None:
    made = Dataset(id=_id(0x13), project_id=_id(1), name="again")
    seen = set()
    for _ in range(2):
        with world.workspace.unit_of_work() as uow:
            uow.datasets.add(made)
        with world.workspace.unit_of_work() as uow:
            seen.add(uow.evidence_mark(made.id))
            uow.datasets.delete(made.id)
    assert None not in seen
    assert len(seen) == 2


# --- through the services, and across files -----------------------------------------------------


def _mark(fixture: Fixture) -> str | None:
    with fixture.workspace.unit_of_work() as uow:
        return uow.evidence_mark(fixture.dataset_id)


def test_labeling_moves_the_mark_only_once_the_asset_is_in_the_dataset(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=2)
    try:
        marks = [_mark(fixture)]
        job = fixture.working()
        fixture.annotations.add(job.id, [_valid(one, "sign") for one in fixture.assets])
        assert _mark(fixture) == marks[0]

        fixture.close_out(job)
        marks.append(_mark(fixture))
        fixture.datasets.promote(fixture.batch_id)
        assert _mark(fixture) == marks[1], "a promotion that adds nothing changes nothing"

        release = fixture.releases.publish(fixture.dataset_id, "v1")
        kinds = AnalyticsScopeKind
        for kind, scope, mark in (
            (kinds.DATASET, fixture.dataset_id, marks[1]),
            (kinds.RELEASE, release.id, None),
        ):
            evidence = ScopeEvidence(fixture.workspace).of(AnalyticsScopeRef(kind=kind, id=scope))
            assert evidence.mark == mark

        correction = fixture.batches.create_correction(fixture.batch_id, "fix")
        again = fixture.working(correction.id)
        marks.append(_mark(fixture))
        fixture.annotations.add(again.id, [_valid(fixture.assets[0], "sign")])
        marks.append(_mark(fixture))
        fixture.datasets.remove_asset(fixture.dataset_id, fixture.assets[1])
        marks.append(_mark(fixture))
        assert len(set(marks)) == len(marks)
    finally:
        fixture.close()


def _triggers(root: Path) -> set[str]:
    with closing(sqlite3.connect(root / "visionset.db")) as connection:
        rows = connection.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")
        return {name for (name,) in rows}


def test_a_restored_backup_keeps_its_triggers_and_never_repeats_a_mark(tmp_path: Path) -> None:
    root, backup, restored = tmp_path / "ws", tmp_path / "backup", tmp_path / "restored"
    world = World(root)
    kept = world.marks()[0]
    WorkspaceService.backups().backup(root, backup)
    statement = _MOVING["label update"]
    assert world.moved_by(statement) == (True, False)
    original = world.marks()[0]
    world.close()

    assert WorkspaceService.backups().verify(backup).ok
    WorkspaceService.backups().restore(backup, restored)
    assert _triggers(restored) == set(EVIDENCE_MARK_TRIGGERS)
    with closing(sqlite3.connect(restored / "visionset.db", isolation_level=None)) as raw:
        raw.execute(statement)
    with WorkspaceService.open(restored) as workspace, workspace.unit_of_work() as uow:
        again = uow.evidence_mark(DATASET)

    assert kept is not None and original is not None and again is not None
    assert original.split("-")[0] == again.split("-")[0] != kept.split("-")[0]
    assert len({kept, original, again}) == 3


def test_a_copied_file_written_to_the_same_number_does_not_repeat_a_mark(tmp_path: Path) -> None:
    World(tmp_path / "ws").close()
    db = tmp_path / "ws" / "visionset.db"
    marks = []
    for name in ("one.db", "two.db"):
        shutil.copy(db, tmp_path / name)
        with closing(sqlite3.connect(tmp_path / name, isolation_level=None)) as raw:
            raw.execute(_MOVING["label update"])
            marks += raw.execute(
                "SELECT number, nonce FROM dataset_evidence_mark WHERE dataset_id = ?",
                (DATASET.hex,),
            ).fetchall()
    assert marks[0][0] == marks[1][0]
    assert marks[0][1] != marks[1][1]


def test_a_file_before_the_revision_gains_a_mark_per_dataset_and_the_triggers(
    tmp_path: Path,
) -> None:
    fresh, old = tmp_path / "fresh.db", tmp_path / "old.db"
    _upgraded(fresh, packaged_chain())
    _upgraded(old, _before(tmp_path, _REVISION))
    datasets = {uuid4().hex, uuid4().hex}
    with closing(sqlite3.connect(old)) as raw, raw:
        raw.execute("INSERT INTO workspace (id, name) VALUES ('w', 'ws')")
        for one in datasets:
            raw.execute(
                "INSERT INTO project (id, workspace_id, name) VALUES (?, 'w', ?)", (one, one)
            )
            raw.execute("INSERT INTO dataset (id, project_id, name) VALUES (?, ?, 't')", (one, one))

    _upgraded(old, packaged_chain())

    assert _schema(old) == _schema(fresh)
    with closing(sqlite3.connect(old)) as raw:
        marks = raw.execute(
            "SELECT dataset_id, number, nonce FROM dataset_evidence_mark"
        ).fetchall()
        names = raw.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'").fetchall()
    assert {one for one, _, _ in marks} == datasets
    assert len({nonce for _, _, nonce in marks}) == 2
    assert {name for (name,) in names} == set(EVIDENCE_MARK_TRIGGERS)


def test_a_file_before_the_deleted_batch_record_gains_it_empty_and_its_marks_move_on_completion(
    tmp_path: Path,
) -> None:
    fresh, old = tmp_path / "fresh.db", tmp_path / "old.db"
    _upgraded(fresh, packaged_chain())
    _upgraded(old, _before(tmp_path, "c9d2e61b7f35"))
    one = uuid4().hex
    with closing(sqlite3.connect(old)) as raw, raw:
        for statement in (
            "INSERT INTO workspace (id, name) VALUES (:id, 'ws')",
            "INSERT INTO project (id, workspace_id, name) VALUES (:id, :id, 'p')",
            "INSERT INTO dataset (id, project_id, name) VALUES (:id, :id, 't')",
            "INSERT INTO asset (id, project_id, content_hash, uri, modality) "
            "VALUES (:id, :id, 'h', 'a.png', 'image')",
            "INSERT INTO dataset_member (id, dataset_id, asset_id) VALUES (:id, :id, :id)",
            "INSERT INTO batch (id, project_id, name, state) "
            "VALUES (:id, :id, 'b', 'in_annotation')",
            "INSERT INTO task_group (id, batch_id, name) VALUES (:id, :id, 'g')",
            "INSERT INTO annotation_job (id, task_group_id, state) VALUES (:id, :id, 'completed')",
            "INSERT INTO annotation_job_asset (job_id, asset_id, progress, began_labeled, "
            "touched_at) VALUES (:id, :id, 'skipped', 1, '2026-01-01T00:00:00+00:00')",
        ):
            raw.execute(statement, {"id": one})

    _upgraded(old, packaged_chain())

    assert _schema(old) == _schema(fresh)
    mark = "SELECT number, nonce FROM dataset_evidence_mark"
    with closing(sqlite3.connect(old)) as raw:
        assert raw.execute("SELECT * FROM worked_in_deleted_batch").fetchall() == []
        assert raw.execute("SELECT began_labeled FROM annotation_job_asset").fetchall() == [(1,)]
        before = raw.execute(mark).fetchall()
        raw.execute("UPDATE batch SET state = 'completed'")
        assert raw.execute(mark).fetchall() != before
