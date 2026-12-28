"""BatchService: the state machine, the pin, and what approval freezes.

No JobService exists yet, so the tests that need a job in a particular state set
it through the unit of work. That is setup, not usage — every batch in here
still moves through the one door.
"""

from __future__ import annotations

import sqlite3
from functools import partial
from io import BytesIO
from itertools import product
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event

from visionset.kernel import (
    AssetNotFound,
    AssetNotInBatch,
    BatchImmutable,
    BatchNotComplete,
    BatchNotEditable,
    BatchNotFound,
    ConfirmationRequired,
    DestructiveSchemaChange,
    EmptyBatch,
    InvalidName,
    InvalidPartition,
    InvalidTransition,
    ProjectNotFound,
    SchemaChangeWouldOrphan,
    SchemaNotFound,
    WorkspaceCorrupt,
)
from visionset.kernel.adapters.sqlite_metadata_store import SqlUnitOfWork
from visionset.kernel.domain import (
    BATCH_TRANSITIONS,
    REPINNABLE_STATES,
    Annotation,
    AnnotationJobState,
    Asset,
    AssetProgress,
    Attribute,
    AttributeValue,
    Batch,
    BatchCompleted,
    BatchDeletion,
    BatchState,
    BboxGeometry,
    BySegments,
    BySize,
    DatasetMember,
    FrameOccurrence,
    Geometry,
    GeometryType,
    LabelClass,
    PolygonGeometry,
    SingleJob,
    Source,
    SourceKind,
    Track,
    TrackObservation,
)
from visionset.kernel.services import (
    BatchService,
    JobService,
    ProjectService,
    SchemaService,
    WorkspaceService,
)

SIGN = LabelClass(name="sign", geometries=(GeometryType.BBOX,))
LANE = LabelClass(name="lane", geometries=(GeometryType.POLYGON,))


class Fixture:
    """A workspace with one project, one schema version, and some assets."""

    def __init__(self, tmp_path: Path, name: str = "ws", *, assets: int = 4) -> None:
        self.workspace = WorkspaceService.init(tmp_path / name)
        self.projects = ProjectService(self.workspace)
        self.schemas = SchemaService(self.workspace)
        self.batches = BatchService(self.workspace)
        self.project = self.projects.create(f"{name}-project")
        self.schemas.create_version(self.project.id, [SIGN])
        self.assets = [self._asset(f"{name}-{index}") for index in range(assets)]

    def _asset(self, seed: str) -> UUID:
        content_hash = self.workspace.blob_store.put(BytesIO(seed.encode()))
        with self.workspace.unit_of_work() as uow:
            return uow.assets.add(
                Asset(
                    project_id=self.project.id,
                    content_hash=content_hash,
                    uri=f"/tmp/{seed}.png",
                )
            ).id

    def in_state(self, state: BatchState) -> UUID:
        """A batch walked to ``state`` through the real transitions."""
        batch = self.batches.create(self.project.id, f"batch-{state.value}", self.assets)
        if state is BatchState.DRAFT:
            return batch.id
        self.batches.approve(batch.id)
        if state is BatchState.APPROVED:
            return batch.id
        self.batches.start(batch.id)
        if state is BatchState.IN_ANNOTATION:
            return batch.id
        self.finish_jobs(batch.id)
        self.batches.complete(batch.id)
        return batch.id

    def finish_jobs(self, batch_id: UUID) -> None:
        """Mark every job of the batch completed, the way ``JobService`` does."""
        with self.workspace.unit_of_work() as uow:
            for job in self.batches.jobs(batch_id):
                uow.annotation_jobs.update(
                    job.model_copy(update={"state": AnnotationJobState.COMPLETED})
                )

    def close(self) -> None:
        self.workspace.close()


# --- the transition table, swept in full --------------------------------------

#: Every move, mapped to the operation that attempts it.
MOVES = {
    BatchState.APPROVED: lambda fixture, batch_id: fixture.batches.approve(batch_id),
    BatchState.IN_ANNOTATION: lambda fixture, batch_id: fixture.batches.start(batch_id),
    BatchState.COMPLETED: lambda fixture, batch_id: fixture.batches.complete(batch_id),
}


def test_the_transition_table_is_the_whole_of_what_is_legal(tmp_path: Path) -> None:
    """Every square of BatchState x BatchState, checked against the table itself.

    Stated this way rather than as a list of allowed pairs, so the test cannot
    drift from ``BATCH_TRANSITIONS`` — it reads it.
    """
    fixture = Fixture(tmp_path)
    for origin, target in product(BatchState, MOVES):
        batch_id = fixture.in_state(origin)
        if target is BatchState.COMPLETED and origin is BatchState.IN_ANNOTATION:
            fixture.finish_jobs(batch_id)  # otherwise the derived check refuses first

        if target in BATCH_TRANSITIONS[origin]:
            assert MOVES[target](fixture, batch_id).state is target, (origin, target)
        else:
            with pytest.raises(InvalidTransition, match="cannot become"):
                moved = MOVES[target](fixture, batch_id)
                pytest.fail(f"{origin} became {moved.state}")
            assert fixture.batches.get(batch_id).state is origin, (origin, target)

    with pytest.raises(InvalidTransition, match="can only become approved"):
        fixture.batches.start(fixture.in_state(BatchState.DRAFT))
    fixture.close()


def test_a_completed_batch_can_go_nowhere() -> None:
    assert BATCH_TRANSITIONS[BatchState.COMPLETED] == frozenset()


# --- creating and curating ----------------------------------------------------


def test_a_new_batch_is_a_draft_with_no_pin_no_jobs_and_no_parent(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    batch = fixture.batches.create(fixture.project.id, "first", fixture.assets)
    assert (batch.state, batch.schema_version) == (BatchState.DRAFT, None)
    assert batch.parent_batch_id is None
    assert fixture.batches.jobs(batch.id) == []
    empty = fixture.batches.create(fixture.project.id, "empty")
    assert fixture.batches.assets(empty.id) == []
    fixture.close()


def test_a_batch_name_is_normalized_never_blank_and_need_not_be_unique(tmp_path: Path) -> None:
    """Unlike a project, a batch is an ephemeral work unit — two "round 2" batches
    are a schedule, not a collision."""
    fixture = Fixture(tmp_path)
    for name in ("  first  ", "round 2", "round 2"):
        fixture.batches.create(fixture.project.id, name)
    with pytest.raises(InvalidName, match="batch name"):
        fixture.batches.create(fixture.project.id, "   ")

    listed = fixture.batches.list(fixture.project.id)
    assert [batch.name for batch in listed] == ["first", "round 2", "round 2"]
    assert len({batch.id for batch in listed}) == 3
    fixture.close()


@pytest.mark.parametrize("state", list(BatchState))
def test_a_rename_changes_the_name_and_nothing_else(tmp_path: Path, state: BatchState) -> None:
    fixture = Fixture(tmp_path)
    batch_id = fixture.in_state(state)
    fixture.batches.create(fixture.project.id, "taken")
    before, jobs = fixture.batches.get(batch_id), fixture.batches.jobs(batch_id)

    renamed = fixture.batches.rename(batch_id, "  taken ")

    assert renamed == before.model_copy(update={"name": "taken"})
    assert fixture.batches.get(batch_id) == renamed
    assert fixture.batches.jobs(batch_id) == jobs
    fixture.close()


def test_a_refused_rename_keeps_the_name(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    batch = fixture.batches.create(fixture.project.id, "first")
    for name in ("   ", "x" * 256, "two\nlines", "bell\x07"):
        with pytest.raises(InvalidName, match="batch name"):
            fixture.batches.rename(batch.id, name)
    assert fixture.batches.get(batch.id).name == "first"
    fixture.close()


def test_assets_can_be_added_and_removed_while_it_is_a_draft(tmp_path: Path) -> None:
    """A draft has no jobs, so nothing downstream describes an asset that leaves."""
    fixture = Fixture(tmp_path)
    batch = fixture.batches.create(fixture.project.id, "first", fixture.assets[:2])

    added = fixture.batches.add_assets(batch.id, fixture.assets[2:])
    assert added.batch.asset_ids == fixture.assets
    assert added.changed == tuple(fixture.assets[2:])
    assert [asset.id for asset in fixture.batches.assets(batch.id)] == fixture.assets

    # Nothing is written, and that is reported rather than left to be inferred.
    again = fixture.batches.add_assets(batch.id, [fixture.assets[1], fixture.assets[1]])
    stranger = fixture.batches.remove_assets(batch.id, [uuid4()])
    for unchanged in (again, stranger):
        assert unchanged.batch.asset_ids == fixture.assets
        assert unchanged.changed == ()

    removed = fixture.batches.remove_assets(batch.id, [fixture.assets[0]])
    assert removed.batch.asset_ids == fixture.assets[1:]
    assert removed.changed == (fixture.assets[0],)
    assert fixture.batches.get(batch.id).asset_ids == fixture.assets[1:]
    assert fixture.batches.jobs(batch.id) == []
    fixture.close()


def test_an_asset_from_another_project_cannot_join_the_batch(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    stranger = Fixture(tmp_path, "other")
    batch = fixture.batches.create(fixture.project.id, "first", fixture.assets)

    with pytest.raises(AssetNotFound, match=str(stranger.assets[0])):
        fixture.batches.add_assets(batch.id, [stranger.assets[0]])
    with pytest.raises(AssetNotFound):
        fixture.batches.create(fixture.project.id, "second", [stranger.assets[0]])
    fixture.close()
    stranger.close()


def test_removing_from_a_draft_leaves_no_job_behind_because_there_are_none(
    tmp_path: Path,
) -> None:
    """Why `draft` is the gate, asserted rather than argued in a docstring.

    Removal is safe here precisely because jobs are cut at approval, so a draft
    has nothing downstream describing the asset going away — no partition to
    invalidate, no per-asset progress row to orphan. That is the whole reason the
    membership routes need no reconciliation step, and it is the kind of claim
    that stays true silently until it does not.
    """
    fixture = Fixture(tmp_path)
    batch = fixture.batches.create(fixture.project.id, "first", fixture.assets)
    assert fixture.batches.jobs(batch.id) == []

    fixture.batches.remove_assets(batch.id, [fixture.assets[0]])

    assert fixture.batches.jobs(batch.id) == []
    assert fixture.batches.get(batch.id).asset_ids == fixture.assets[1:]
    fixture.close()


def test_membership_is_frozen_once_the_batch_leaves_draft(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    for state in set(BatchState) - {BatchState.DRAFT}:
        batch_id = fixture.in_state(state)

        with pytest.raises(BatchNotEditable, match="skipped"):
            fixture.batches.add_assets(batch_id, [fixture.assets[0]])
        with pytest.raises(BatchNotEditable):
            fixture.batches.remove_assets(batch_id, [fixture.assets[0]])
        assert fixture.batches.get(batch_id).asset_ids == fixture.assets, state
    fixture.close()


# --- approval: the pin and the partition --------------------------------------


def test_approval_pins_the_active_schema_version(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN, LANE])
    batch = fixture.batches.create(fixture.project.id, "first", fixture.assets)

    assert fixture.batches.approve(batch.id).schema_version == 2
    fixture.close()


def test_an_additive_version_moves_every_open_pin_onto_it(tmp_path: Path) -> None:
    """#381, and the inversion of the rule that stood before it.

    The pin used to move only when somebody asked. It now follows a version that
    *widens* the contract, across every batch open enough to take one — because a
    wider contract cannot invalidate a label already drawn, so there is nothing for
    the old rule to have been protecting on this path.

    What the old rule was really about is the test below: a schema that **narrows**
    mid-batch would change the rules under work in flight, and that still never
    happens on its own.
    """
    fixture = Fixture(tmp_path)
    approved = fixture.batches.create(fixture.project.id, "first", fixture.assets)
    fixture.batches.approve(approved.id)
    working = fixture.in_state(BatchState.IN_ANNOTATION)

    published = fixture.schemas.create_version(fixture.project.id, [SIGN, LANE])

    assert fixture.batches.get(approved.id).schema_version == 2
    assert fixture.batches.get(working).schema_version == 2
    # Named, not merely moved: a publish that silently caught two batches up is
    # exactly the invisible success this return value exists to prevent.
    assert set(published.advanced_batches) == {approved.id, working}
    fixture.close()


def test_a_narrowing_version_moves_no_pin_at_all(tmp_path: Path) -> None:
    """The half of the old rule that survives, and the whole of the safety argument.

    A narrowing version is the one that would change the rules under work in
    flight, so it never follows on its own — with the flag or without it. The flag
    says *publish this*, never *and drag every open batch across it*; moving a pin
    over a narrowing is still `repin`, one batch at a time, against that batch's
    own labels.
    """
    fixture = Fixture(tmp_path)
    batch = fixture.batches.create(fixture.project.id, "first", fixture.assets)
    fixture.batches.approve(batch.id)

    published = fixture.schemas.create_version(fixture.project.id, [LANE], allow_destructive=True)

    assert fixture.batches.get(batch.id).schema_version == 1
    assert published.advanced_batches == ()
    fixture.close()


def test_a_batch_left_behind_by_a_narrowing_is_not_dragged_across_it_later(
    tmp_path: Path,
) -> None:
    """The defect a browser walk found, and the reason the diff is **per batch**.

    A batch that declined to follow a narrowing is *behind* the active version.
    The next version can then be additive against **active** while being a
    narrowing against **that batch's own pin** — and diffing once against active
    would drag it across the very change it was protected from, leaving the labels
    it holds under a class its pin still declares describing a contract it no
    longer does.

    Here: pinned at v1 with `sign`; v2 drops `sign` for `lane` and the batch
    rightly stays; v3 adds `crossing` to v2 and is additive against active — but
    against v1 it still loses `sign`, so this batch must not move.

    Every earlier test in this file has its batch already on the active version,
    where the two diffs are the same one. That is why none of them could see this.
    """
    fixture = Fixture(tmp_path)
    batch = fixture.batches.create(fixture.project.id, "first", fixture.assets)
    fixture.batches.approve(batch.id)
    assert fixture.batches.get(batch.id).schema_version == 1

    fixture.schemas.create_version(fixture.project.id, [LANE], allow_destructive=True)
    assert fixture.batches.get(batch.id).schema_version == 1

    published = fixture.schemas.create_version(
        fixture.project.id, [LANE, LabelClass(name="crossing", geometry=GeometryType.BBOX)]
    )

    assert published.published.version == 3
    assert published.advanced_batches == ()
    assert fixture.batches.get(batch.id).schema_version == 1
    # And the manual route is still open, which is the whole point of it existing:
    # crossing a narrowing is a decision about *this* batch's labels.
    assert fixture.batches.repin(batch.id, allow_destructive=True).schema_version == 3
    fixture.close()


def test_two_batches_at_different_versions_are_judged_one_at_a_time(tmp_path: Path) -> None:
    """One publish, two answers — which a single diff against active cannot give."""
    fixture = Fixture(tmp_path)
    behind = fixture.batches.create(fixture.project.id, "behind", fixture.assets)
    fixture.batches.approve(behind.id)
    fixture.schemas.create_version(fixture.project.id, [LANE], allow_destructive=True)

    current = fixture.batches.create(fixture.project.id, "current", fixture.assets)
    fixture.batches.approve(current.id)
    assert fixture.batches.get(current.id).schema_version == 2

    published = fixture.schemas.create_version(
        fixture.project.id, [LANE, LabelClass(name="crossing", geometry=GeometryType.BBOX)]
    )

    assert published.advanced_batches == (current.id,)
    assert fixture.batches.get(behind.id).schema_version == 1
    assert fixture.batches.get(current.id).schema_version == 3
    fixture.close()


def test_a_draft_and_a_completed_batch_are_left_where_they_are(tmp_path: Path) -> None:
    """The two states outside `REPINNABLE_STATES`, and they are outside it for opposite reasons.

    A draft has no pin to move — approval takes the active version, which is this
    one anyway. A completed batch's pin is the record of what its work was judged
    against, and rewriting it would rewrite the record rather than the rules.
    """
    fixture = Fixture(tmp_path)
    draft = fixture.in_state(BatchState.DRAFT)
    completed = fixture.in_state(BatchState.COMPLETED)
    pinned = fixture.batches.get(completed).schema_version

    published = fixture.schemas.create_version(fixture.project.id, [SIGN, LANE])

    assert fixture.batches.get(draft).schema_version is None
    assert fixture.batches.get(completed).schema_version == pinned
    assert published.advanced_batches == ()
    # And the draft takes the new version when it is approved, rather than the one
    # that was active when it was created.
    assert fixture.batches.approve(draft).schema_version == 2
    fixture.close()


def test_publishing_the_contract_already_in_force_moves_nothing(tmp_path: Path) -> None:
    """#583's no-op stays a no-op: nothing was written, so nothing follows it.

    Catching a lagging batch up here would give an operation that writes nothing
    an effect, which is the one thing "publishing what is already in force writes
    nothing" cannot mean.
    """
    fixture = Fixture(tmp_path)
    batch = fixture.batches.create(fixture.project.id, "first", fixture.assets)
    fixture.batches.approve(batch.id)

    published = fixture.schemas.create_version(fixture.project.id, [SIGN])

    assert published.published.version == 1
    assert published.advanced_batches == ()
    assert fixture.batches.get(batch.id).schema_version == 1
    fixture.close()


def test_approval_needs_a_schema_to_pin(tmp_path: Path) -> None:
    """Inventing version 1 here would be the second door SchemaService closed."""
    workspace = WorkspaceService.init(tmp_path / "bare")
    project = ProjectService(workspace).create("no-schema")
    batches = BatchService(workspace)
    content_hash = workspace.blob_store.put(BytesIO(b"pixels"))
    with workspace.unit_of_work() as uow:
        asset = uow.assets.add(
            Asset(project_id=project.id, content_hash=content_hash, uri="/tmp/a.png")
        )
    batch = batches.create(project.id, "first", [asset.id])

    with pytest.raises(SchemaNotFound):
        batches.approve(batch.id)
    assert batches.get(batch.id).state is BatchState.DRAFT
    workspace.close()


def test_an_empty_batch_cannot_be_approved(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    batch = fixture.batches.create(fixture.project.id, "empty")
    with pytest.raises(EmptyBatch, match="could never complete"):
        fixture.batches.approve(batch.id)
    fixture.close()


def test_approval_creates_one_task_group_and_one_job_per_segment(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    one, two, three, four = fixture.assets
    for partition, expected in (
        ((), [[one, two, three, four]]),
        ((SingleJob(),), [[one, two, three, four]]),
        ((BySize(size=2),), [[one, two], [three, four]]),
        ((BySegments(segments=((one,), (two, three, four))),), [[one], [two, three, four]]),
    ):
        batch = fixture.batches.create(fixture.project.id, "first", fixture.assets)
        fixture.batches.approve(batch.id, *partition)

        with fixture.workspace.unit_of_work() as uow:
            assert len(uow.task_groups.list(batch.id)) == 1, partition
        assert [job.progress for job in fixture.batches.jobs(batch.id)] == [
            dict.fromkeys(segment, AssetProgress.UNANNOTATED) for segment in expected
        ], partition
    fixture.close()


def test_a_refused_approval_leaves_no_group_and_no_jobs(tmp_path: Path) -> None:
    """Approval is one transaction: it freezes everything or nothing."""
    fixture = Fixture(tmp_path)
    batch = fixture.batches.create(fixture.project.id, "first", fixture.assets)

    with pytest.raises(InvalidPartition):
        fixture.batches.approve(batch.id, BySegments(segments=((fixture.assets[0],),)))

    with fixture.workspace.unit_of_work() as uow:
        assert uow.task_groups.list(batch.id) == []
    assert fixture.batches.jobs(batch.id) == []
    assert fixture.batches.get(batch.id).state is BatchState.DRAFT
    fixture.close()


# --- completion is derived ----------------------------------------------------


def test_a_batch_cannot_complete_while_a_job_is_outstanding(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    batch_id = fixture.in_state(BatchState.IN_ANNOTATION)
    for unfinished in (AnnotationJobState.PENDING, AnnotationJobState.IN_PROGRESS):
        with fixture.workspace.unit_of_work() as uow:
            first = fixture.batches.jobs(batch_id)[0]
            uow.annotation_jobs.update(first.model_copy(update={"state": unfinished}))

        with pytest.raises(BatchNotComplete, match="1 of 1 jobs still unfinished"):
            fixture.batches.complete(batch_id)
        assert fixture.batches.get(batch_id).state is BatchState.IN_ANNOTATION
    fixture.finish_jobs(batch_id)
    assert fixture.batches.complete(batch_id).state is BatchState.COMPLETED
    fixture.close()


# --- finishing: the jobs and the batch in one transaction ---------------------


def _three_jobs(fixture: Fixture) -> tuple[UUID, list[UUID]]:
    """An open batch cut into three jobs: one pending, one in progress, one completed.

    Every asset is skipped, so the batch declares ``complete``.
    """
    batch = fixture.batches.create(fixture.project.id, "three", fixture.assets[:3])
    fixture.batches.approve(batch.id, BySize(size=1))
    fixture.batches.start(batch.id)
    jobs = JobService(fixture.workspace)
    job_ids = [job.id for job in fixture.batches.jobs(batch.id)]
    for job_id, asset_id in zip(job_ids, fixture.assets[:3], strict=True):
        jobs.mark(job_id, asset_id, AssetProgress.SKIPPED)
    jobs.start(job_ids[1])
    jobs.start(job_ids[2])
    jobs.complete(job_ids[2])
    return batch.id, job_ids


def test_finish_completes_every_job_whatever_its_state_and_then_the_batch(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    batch_id, job_ids = _three_jobs(fixture)
    announced: list[BatchCompleted] = []
    fixture.workspace.event_bus.subscribe(BatchCompleted, announced.append)

    finished = fixture.batches.finish(batch_id)

    assert finished.batch.state is BatchState.COMPLETED
    assert finished.jobs_completed == 2
    assert [job.state for job in fixture.batches.jobs(batch_id)] == [
        AnnotationJobState.COMPLETED
    ] * 3
    assert [event.batch_id for event in announced] == [batch_id]
    assert {job.id for job in fixture.batches.jobs(batch_id)} == set(job_ids)
    fixture.close()


def test_finish_refuses_an_unsettled_asset_and_moves_nothing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    batch_id, job_ids = _three_jobs(fixture)
    JobService(fixture.workspace).mark(job_ids[1], fixture.assets[1], AssetProgress.UNANNOTATED)
    announced: list[BatchCompleted] = []
    fixture.workspace.event_bus.subscribe(BatchCompleted, announced.append)

    with pytest.raises(BatchNotComplete, match="1 of 3 assets still unsettled"):
        fixture.batches.finish(batch_id)

    assert fixture.batches.get(batch_id).state is BatchState.IN_ANNOTATION
    assert [job.state for job in fixture.batches.jobs(batch_id)] == [
        AnnotationJobState.PENDING,
        AnnotationJobState.IN_PROGRESS,
        AnnotationJobState.COMPLETED,
    ]
    assert announced == []
    fixture.close()


def test_finish_refuses_a_batch_that_is_not_in_annotation(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    for state in set(BatchState) - {BatchState.IN_ANNOTATION}:
        batch_id = fixture.in_state(state)
        with pytest.raises(InvalidTransition):
            fixture.batches.finish(batch_id)
        assert fixture.batches.get(batch_id).state is state
    fixture.close()


# --- reading and deleting -----------------------------------------------------


def test_naming_something_that_does_not_exist_is_refused(tmp_path: Path) -> None:
    """Listing is scoped by project, and an unknown one is not an empty listing."""
    fixture = Fixture(tmp_path)
    batches = fixture.batches
    with pytest.raises(BatchNotFound, match="no batch"):
        batches.get(uuid4())
    for call in (
        batches.assets,
        batches.repin,
        batches.finish,
        batches.delete,
        partial(batches.delete, confirm=True),
    ):
        with pytest.raises(BatchNotFound):
            call(uuid4())
    with pytest.raises(ProjectNotFound):
        batches.list(uuid4())
    fixture.close()


def test_a_batch_from_another_workspace_reads_as_missing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, "one")
    stranger = Fixture(tmp_path, "two")
    theirs = stranger.batches.create(stranger.project.id, "theirs", stranger.assets)

    with pytest.raises(BatchNotFound):
        fixture.batches.get(theirs.id)
    fixture.close()
    stranger.close()


def test_deleting_a_batch_takes_its_jobs_and_the_assets_nothing_else_uses(tmp_path: Path) -> None:
    for state in (BatchState.DRAFT, BatchState.APPROVED, BatchState.IN_ANNOTATION):
        fixture = Fixture(tmp_path, state.value)
        _annotate(fixture, fixture.assets[0], "sign", version=1)
        batch_id = fixture.in_state(state)
        spare = fixture._asset("in no batch")
        with pytest.raises(
            ConfirmationRequired, match="deletes 4 assets and 1 annotation; confirm"
        ):
            fixture.batches.delete(batch_id)
        assert fixture.batches.get(batch_id).state is state
        assert _stored(fixture) == {*fixture.assets, spare}
        hashes = _hashes(fixture)

        previewed = fixture.batches.deletion(batch_id)
        assert fixture.batches.delete(batch_id, confirm=True) == previewed

        assert previewed == BatchDeletion(assets_deleted=4, assets_kept=0, annotations_deleted=1)
        with pytest.raises(BatchNotFound):
            fixture.batches.get(batch_id)
        assert _stored(fixture) == {spare}
        for table in ("task_group", "annotation_job", "annotation_job_asset", "annotation"):
            assert _count(fixture, table) == 0, table
        assert all(fixture.workspace.blob_store.exists(one) for one in hashes)
        fixture.close()


@pytest.mark.parametrize("other", list(BatchState))
def test_an_asset_another_batch_holds_in_any_state_is_kept(
    tmp_path: Path, other: BatchState
) -> None:
    """A mixed batch: two assets held elsewhere stay with their labels, two go."""
    fixture = Fixture(tmp_path)
    everything = list(fixture.assets)
    fixture.assets = everything[:2]
    keeper = fixture.in_state(other)
    for asset_id in everything:
        _annotate(fixture, asset_id, "sign", version=1)
    going = fixture.batches.create(fixture.project.id, "going", everything)

    previewed = fixture.batches.deletion(going.id)
    assert fixture.batches.delete(going.id, confirm=True) == previewed

    assert previewed == BatchDeletion(assets_deleted=2, assets_kept=2, annotations_deleted=2)
    assert _stored(fixture) == set(everything[:2])
    assert fixture.batches.get(keeper).asset_ids == everything[:2]
    assert _count(fixture, "annotation") == 2
    fixture.close()


def test_a_dataset_member_is_kept_without_any_other_batch(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    member, *rest = fixture.assets
    _annotate(fixture, member, "sign", version=1)
    batch = fixture.batches.create(fixture.project.id, "going", fixture.assets)
    with fixture.workspace.unit_of_work() as uow:
        (dataset,) = uow.datasets.list(fixture.project.id)
        uow.dataset_members.add(DatasetMember(dataset_id=dataset.id, asset_id=member))

    assert fixture.batches.delete(batch.id, confirm=True) == BatchDeletion(
        assets_deleted=len(rest), assets_kept=1, annotations_deleted=0
    )
    assert _stored(fixture) == {member}
    assert _count(fixture, "annotation") == 1
    fixture.close()


def test_deleting_a_batch_takes_everything_that_hangs_off_a_deleted_asset(tmp_path: Path) -> None:
    """Every table that names an asset, so one added later without a cascade fails here."""
    fixture = Fixture(tmp_path, assets=3)
    kept, gone, partner = fixture.assets
    for asset_id in fixture.assets:
        _annotate(fixture, asset_id, "sign", version=1)
    fixture.batches.create(fixture.project.id, "keeper", [kept])
    batch = fixture.batches.create(fixture.project.id, "going", fixture.assets)
    with fixture.workspace.unit_of_work() as uow:
        source = uow.sources.add(
            Source(
                project_id=fixture.project.id,
                kind=SourceKind.IMAGE_DIRECTORY,
                name="clip",
                locator="/tmp/clip",
            )
        )
        occurrences = [
            uow.frame_occurrences.add(
                FrameOccurrence(
                    source_id=source.id, position=position, timestamp=None, asset_id=asset_id
                )
            )
            for position, asset_id in enumerate(fixture.assets)
        ]
        emptied, shared, already_empty = (
            uow.tracks.add(Track(source_id=source.id, label_class="sign")) for _ in range(3)
        )
        for track, index in ((emptied, 1), (shared, 0), (shared, 2)):
            (label,) = uow.annotations.list(fixture.assets[index])
            uow.track_observations.add(
                TrackObservation(
                    track_id=track.id,
                    occurrence_id=occurrences[index].id,
                    annotation_id=label.id,
                )
            )
    with sqlite3.connect(fixture.workspace.root / "visionset.db") as raw:
        for asset_id in (kept, gone):
            raw.execute(
                "INSERT INTO asset_embedding (key, asset_id, kind, model_id, revision, "
                "preprocessing_hash, dimension, content_hash, created_at) "
                "VALUES ('k', ?, 'image', 'm', 'r', 'p', 1, 'c', '2026-01-01T00:00:00+00:00')",
                (asset_id.hex,),
            )
    raw.close()

    deletion = fixture.batches.delete(batch.id, confirm=True)

    assert deletion == BatchDeletion(assets_deleted=2, assets_kept=1, annotations_deleted=2)
    with fixture.workspace.unit_of_work() as uow:
        assert {track.id for track in uow.tracks.list(source.id)} == {shared.id, already_empty.id}
        assert [one.asset_id for one in uow.frame_occurrences.list(source.id)] == [kept]
        assert len(uow.track_observations.list(shared.id)) == 1
    assert _count(fixture, "asset_embedding") == 1
    with sqlite3.connect(fixture.workspace.root / "visionset.db") as raw:
        assert raw.execute("PRAGMA foreign_key_check").fetchall() == []
        tables = [
            name
            for (name,) in raw.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            if any(column[1] == "asset_id" for column in raw.execute(f"PRAGMA table_info({name})"))
        ]
        assert "asset_depth" in tables
        for table in tables:
            held = raw.execute(
                f"SELECT count(*) FROM {table} WHERE asset_id IN (?, ?)", (gone.hex, partner.hex)
            ).fetchone()
            assert held == (0,), table
    raw.close()
    fixture.close()


def test_a_deletion_that_fails_part_way_leaves_everything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = Fixture(tmp_path)
    _annotate(fixture, fixture.assets[0], "sign", version=1)
    batch_id = fixture.in_state(BatchState.IN_ANNOTATION)
    delete = SqlUnitOfWork.delete_batch

    def fails_after(*args: Any, **kwargs: Any) -> BatchDeletion:
        delete(*args, **kwargs)
        raise RuntimeError("the disk went away")

    monkeypatch.setattr(SqlUnitOfWork, "delete_batch", fails_after)
    with pytest.raises(RuntimeError):
        fixture.batches.delete(batch_id, confirm=True)

    assert fixture.batches.get(batch_id).asset_ids == fixture.assets
    assert len(fixture.batches.jobs(batch_id)) == 1
    assert _count(fixture, "annotation") == 1
    fixture.close()


def test_a_large_batch_is_deleted_in_a_fixed_number_of_small_statements(
    tmp_path: Path,
) -> None:
    """Nothing per asset: neither a round trip nor a bound parameter, which SQLite limits."""
    fixture = Fixture(tmp_path, assets=0)
    count = 2_000
    with fixture.workspace.unit_of_work() as uow:
        stored = uow.assets.add_many(
            [
                Asset(project_id=fixture.project.id, content_hash=f"{n:064x}", uri=f"/{n}.png")
                for n in range(count)
            ]
        )
    batch = fixture.batches.create(fixture.project.id, "large")
    with sqlite3.connect(fixture.workspace.root / "visionset.db") as raw:
        raw.executemany(
            "INSERT INTO batch_asset (batch_id, asset_id, position) VALUES (?, ?, ?)",
            [(batch.id.hex, asset.id.hex, index) for index, asset in enumerate(stored)],
        )
    raw.close()

    bound: list[int] = []
    engine = fixture.workspace._metadata_store.engine  # type: ignore[attr-defined]
    event.listen(engine, "before_cursor_execute", lambda *args: bound.append(len(args[3])))
    deletion = fixture.batches.delete(batch.id, confirm=True)

    assert deletion.assets_deleted == count
    assert len(bound) < 25 and max(bound) < 50
    assert _count(fixture, "asset") == 0
    fixture.close()


def test_the_preview_refuses_a_batch_that_cannot_be_deleted(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    with pytest.raises(BatchImmutable):
        fixture.batches.deletion(fixture.in_state(BatchState.COMPLETED))
    with pytest.raises(BatchNotFound):
        fixture.batches.deletion(uuid4())
    fixture.close()


def _stored(fixture: Fixture) -> set[UUID]:
    with fixture.workspace.unit_of_work() as uow:
        return {asset.id for asset in uow.assets.list(fixture.project.id)}


def _hashes(fixture: Fixture) -> list[str]:
    with fixture.workspace.unit_of_work() as uow:
        return [asset.content_hash for asset in uow.assets.list(fixture.project.id)]


def _count(fixture: Fixture, table: str) -> int:
    raw = sqlite3.connect(fixture.workspace.root / "visionset.db")
    try:
        return int(raw.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
    finally:
        raw.close()


def test_a_completed_batch_cannot_be_deleted_and_no_flag_lifts_it(tmp_path: Path) -> None:
    """`BATCH_TRANSITIONS` says completed has no exit; delete is not a back door."""
    fixture = Fixture(tmp_path)
    batch_id = fixture.in_state(BatchState.COMPLETED)

    for confirm in (False, True):
        with pytest.raises(BatchImmutable, match="completed"):
            fixture.batches.delete(batch_id, confirm=confirm)

    assert fixture.batches.get(batch_id).state is BatchState.COMPLETED
    fixture.close()


# --- re-pinning: the one way the pin moves ------------------------------------


#: A class accepting both shapes, and the narrowing that takes one away. #592
_CAR_BOTH = LabelClass(name="car", geometries=(GeometryType.BBOX, GeometryType.POLYGON))
_CAR_BOX = LabelClass(name="car", geometries=(GeometryType.BBOX,))
_A_POLYGON = PolygonGeometry(points=[(0.0, 0.0), (4.0, 0.0), (4.0, 4.0)])
_A_BOX = BboxGeometry(x=0, y=0, width=4, height=4)


def _annotate(
    fixture: Fixture,
    asset_id: UUID,
    label_class: str,
    version: int,
    geometry: Geometry | None = None,
    attributes: dict[str, AttributeValue] | None = None,
) -> None:
    """Put one annotation on an asset, the way the delete tests above do.

    Straight through the unit of work rather than ``AnnotationService``: what
    these tests need is a label sitting under a class, and routing it through the
    service would drag a job and a progress transition in with it.
    """
    # Named at the call for a class accepting more than one shape, because since
    # #592 the pair is what the orphan gate matches on and a default cannot know
    # which of them a test means. The `sign`/`lane` split below is the old rule,
    # kept for every caller that has only one shape to pick from.
    geometry = geometry or (
        BboxGeometry(x=0, y=0, width=4, height=4)
        if label_class == "sign"
        else PolygonGeometry(points=[(0.0, 0.0), (4.0, 0.0), (4.0, 4.0)])
    )
    with fixture.workspace.unit_of_work() as uow:
        uow.annotations.add(
            Annotation(
                asset_id=asset_id,
                label_class=label_class,
                schema_version=version,
                geometry=geometry,
                attributes=attributes or {},
                provenance="human",
            )
        )


def test_repinning_is_legal_exactly_where_the_domain_says_it_is(tmp_path: Path) -> None:
    """Every BatchState, checked against ``REPINNABLE_STATES`` itself.

    Reads the set rather than restating it, the way the transition sweep above
    reads ``BATCH_TRANSITIONS``, so the test cannot drift from the rule.
    """
    fixture = Fixture(tmp_path)
    batches = {state: fixture.in_state(state) for state in BatchState}
    fixture.schemas.create_version(fixture.project.id, [SIGN, LANE])

    for state, batch_id in batches.items():
        before = fixture.batches.get(batch_id)
        if state in REPINNABLE_STATES:
            assert fixture.batches.repin(batch_id).schema_version == 2, state
        else:
            with pytest.raises(InvalidTransition, match="schema pin cannot move"):
                fixture.batches.repin(batch_id)
            assert before.schema_version == (None if state is BatchState.DRAFT else 1)
        # Re-pinning onto the version already pinned changes nothing.
        assert fixture.batches.get(batch_id) == before, state
    fixture.close()


def test_a_narrowing_schema_needs_the_flag(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN, LANE])
    batch_id = fixture.in_state(BatchState.IN_ANNOTATION)
    fixture.schemas.create_version(fixture.project.id, [SIGN], allow_destructive=True)

    with pytest.raises(DestructiveSchemaChange, match="accept the destructive change"):
        fixture.batches.repin(batch_id)
    assert fixture.batches.get(batch_id).schema_version == 2

    assert fixture.batches.repin(batch_id, allow_destructive=True).schema_version == 3
    fixture.close()


def test_the_flag_does_not_help_when_this_batch_holds_the_labels(tmp_path: Path) -> None:
    """The batch-scoped sibling of ``SchemaChangeWouldOrphan``. No override."""
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN, LANE])
    batch_id = fixture.in_state(BatchState.IN_ANNOTATION)
    # Version 3 is creatable because nothing is labeled 'lane' yet; the label
    # arrives afterwards, judged against this batch's own pin of 2.
    fixture.schemas.create_version(fixture.project.id, [SIGN], allow_destructive=True)
    _annotate(fixture, fixture.assets[0], "lane", version=2)

    with pytest.raises(SchemaChangeWouldOrphan, match="'lane' \\(1\\)"):
        fixture.batches.repin(batch_id, allow_destructive=True)
    assert fixture.batches.get(batch_id).schema_version == 2
    fixture.close()


def test_a_repin_dropping_a_shape_this_batch_never_drew_is_not_refused(tmp_path: Path) -> None:
    """#592 one scope down: the re-pin gate matches the pair too.

    The batch holds a `car` box; the active version takes `car`'s polygon away.
    Nothing this batch holds stops being valid, so the refusal with no override
    must not fire — while the change is still a narrowing and still needs the
    flag.
    """
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN, _CAR_BOTH])
    batch_id = fixture.in_state(BatchState.IN_ANNOTATION)
    fixture.schemas.create_version(fixture.project.id, [SIGN, _CAR_BOX], allow_destructive=True)
    # Named, not defaulted: `car` accepts both, so which one this batch drew is
    # the entire question the test is asking.
    _annotate(fixture, fixture.assets[0], "car", version=2, geometry=_A_BOX)

    assert fixture.batches.repin(batch_id, allow_destructive=True).schema_version == 3
    fixture.close()


_SIGN_OCCLUDED = SIGN.model_copy(
    update={"attributes": (Attribute(name="occluded", kind="boolean"),)}
)


def test_a_repin_dropping_an_attribute_this_batch_never_set_is_not_refused(
    tmp_path: Path,
) -> None:
    """The attribute grain, one scope down: a batch whose labels never set the
    attribute being removed holds nothing the narrower version stops describing."""
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [_SIGN_OCCLUDED])
    batch_id = fixture.in_state(BatchState.IN_ANNOTATION)
    fixture.schemas.create_version(fixture.project.id, [SIGN], allow_destructive=True)
    _annotate(fixture, fixture.assets[0], "sign", version=2)

    assert fixture.batches.repin(batch_id, allow_destructive=True).schema_version == 3
    fixture.close()


def test_a_repin_dropping_an_attribute_this_batch_set_is_still_refused(tmp_path: Path) -> None:
    """The half that keeps the one above honest — same narrowing, attribute set."""
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [_SIGN_OCCLUDED])
    batch_id = fixture.in_state(BatchState.IN_ANNOTATION)
    fixture.schemas.create_version(fixture.project.id, [SIGN], allow_destructive=True)
    _annotate(fixture, fixture.assets[0], "sign", version=2)
    _annotate(fixture, fixture.assets[1], "sign", version=2, attributes={"occluded": True})

    with pytest.raises(SchemaChangeWouldOrphan, match="'sign' \\(1\\)"):
        fixture.batches.repin(batch_id, allow_destructive=True)
    assert fixture.batches.get(batch_id).schema_version == 2
    fixture.close()


def test_the_repin_refusal_counts_only_what_it_would_orphan(tmp_path: Path) -> None:
    """Two boxes and one polygon in the batch: the report says **1**, not 3.

    ``SchemaService``'s count has the same rule and its own test; this is the
    batch scope, and it exists because a mutation proved the two were not the
    same assertion — dropping the filter here left every test green while the
    refusal described a blast radius three times the real one.
    """
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN, _CAR_BOTH])
    batch_id = fixture.in_state(BatchState.IN_ANNOTATION)
    fixture.schemas.create_version(fixture.project.id, [SIGN, _CAR_BOX], allow_destructive=True)
    _annotate(fixture, fixture.assets[0], "car", version=2, geometry=_A_BOX)
    _annotate(fixture, fixture.assets[1], "car", version=2, geometry=_A_BOX)
    _annotate(fixture, fixture.assets[0], "car", version=2, geometry=_A_POLYGON)

    with pytest.raises(SchemaChangeWouldOrphan, match="'car' \\(1\\)") as caught:
        fixture.batches.repin(batch_id, allow_destructive=True)
    assert [(one.label_class, one.annotations, one.assets) for one in caught.value.blockers] == [
        ("car", 1, 1)
    ]
    assert fixture.batches.get(batch_id).schema_version == 2
    fixture.close()


def test_a_certain_orphan_refusal_comes_before_the_missing_flag(tmp_path: Path) -> None:
    """#963, batch scope: the first refusal is the final one when labels are at stake."""
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN, _CAR_BOTH])
    batch_id = fixture.in_state(BatchState.IN_ANNOTATION)
    fixture.schemas.create_version(fixture.project.id, [SIGN, _CAR_BOX], allow_destructive=True)
    _annotate(fixture, fixture.assets[0], "car", version=2, geometry=_A_POLYGON)

    with pytest.raises(SchemaChangeWouldOrphan, match="'car' \\(1\\)"):
        fixture.batches.repin(batch_id)
    fixture.close()


def test_a_label_in_another_batch_does_not_block_this_one(tmp_path: Path) -> None:
    """The scope is what makes this different from ``SchemaService``'s refusal.

    That one asks about the whole project, because it is narrowing the project's
    contract. This one asks about one batch, because only labels judged by *this*
    pin are at stake.
    """
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN, LANE])
    mine = fixture.batches.create(fixture.project.id, "mine", fixture.assets[:2])
    theirs = fixture.batches.create(fixture.project.id, "theirs", fixture.assets[2:])
    fixture.batches.approve(mine.id)
    fixture.batches.approve(theirs.id)
    fixture.schemas.create_version(fixture.project.id, [SIGN], allow_destructive=True)
    _annotate(fixture, fixture.assets[2], "lane", version=2)

    assert fixture.batches.repin(mine.id, allow_destructive=True).schema_version == 3

    with pytest.raises(SchemaChangeWouldOrphan):
        fixture.batches.repin(theirs.id, allow_destructive=True)
    fixture.close()


def test_annotations_already_written_keep_the_version_they_were_stamped_with(
    tmp_path: Path,
) -> None:
    """Releases already mix versions; a re-pin does not rewrite history either."""
    fixture = Fixture(tmp_path)
    batch_id = fixture.in_state(BatchState.IN_ANNOTATION)
    _annotate(fixture, fixture.assets[0], "sign", version=1)
    fixture.schemas.create_version(fixture.project.id, [SIGN, LANE])

    fixture.batches.repin(batch_id)

    with fixture.workspace.unit_of_work() as uow:
        assert [a.schema_version for a in uow.annotations.list(fixture.assets[0])] == [1]
    fixture.close()


def test_a_batch_pinned_to_a_version_that_is_not_stored_is_corruption(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    batch_id = fixture.in_state(BatchState.APPROVED)
    fixture.schemas.create_version(fixture.project.id, [SIGN, LANE])
    with fixture.workspace.unit_of_work() as uow:
        batch = uow.batches.get(batch_id)
        assert batch is not None
        uow.batches.update(batch.model_copy(update={"schema_version": 99}))

    with pytest.raises(WorkspaceCorrupt, match="not stored"):
        fixture.batches.repin(batch_id)
    fixture.close()


# --- lineage (audit G4) -------------------------------------------------------


def test_an_asset_lists_every_batch_that_carries_it_oldest_first(tmp_path: Path) -> None:
    """The membership edge walked backwards. An asset in none is `[]`, not a refusal."""
    fixture = Fixture(tmp_path)
    both, one, none, _ = fixture.assets
    first = fixture.batches.create(fixture.project.id, "first", [both, one])
    second = fixture.batches.create(fixture.project.id, "second", [both])

    def holding(asset_id: UUID) -> list[UUID]:
        return [batch.id for batch in fixture.batches.holding(asset_id)]

    assert holding(both) == [first.id, second.id]
    assert holding(one) == [first.id]
    assert holding(none) == []

    fixture.batches.remove_assets(first.id, [both])

    assert holding(both) == [second.id]
    assert holding(one) == [first.id]
    fixture.close()


# --- corrections (audit G1, G7) -----------------------------------------------


def _completed(fixture: Fixture, name: str = "first") -> Batch:
    """A batch walked all the way to `completed` — the only state a correction cuts from."""
    batch = fixture.batches.create(fixture.project.id, name, fixture.assets)
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    jobs = JobService(fixture.workspace)
    jobs.start(job.id)
    for asset_id in fixture.assets:
        jobs.mark(job.id, asset_id, AssetProgress.SKIPPED)
    jobs.complete(job.id)
    return fixture.batches.complete(batch.id)


def test_a_correction_carries_the_parents_whole_membership_or_a_named_subset(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    parent = _completed(fixture)

    child = fixture.batches.create_correction(parent.id, "round two")
    subset = fixture.batches.create_correction(parent.id, "one frame", fixture.assets[:1])

    assert child.asset_ids == parent.asset_ids
    assert child.state is BatchState.DRAFT
    assert fixture.batches.get(child.id).parent_batch_id == parent.id
    assert subset.asset_ids == fixture.assets[:1]
    # And the parent has not moved — the whole point of forward-only correction.
    assert fixture.batches.get(parent.id).state is BatchState.COMPLETED
    fixture.close()


def test_a_correction_refuses_an_asset_the_parent_never_carried(tmp_path: Path) -> None:
    """Otherwise the lineage would be a claim about nothing."""
    fixture = Fixture(tmp_path)
    parent = fixture.batches.create(fixture.project.id, "half", fixture.assets[:2])
    fixture.batches.approve(parent.id)
    (job,) = fixture.batches.jobs(parent.id)
    fixture.batches.start(parent.id)
    jobs = JobService(fixture.workspace)
    jobs.start(job.id)
    for asset_id in fixture.assets[:2]:
        jobs.mark(job.id, asset_id, AssetProgress.SKIPPED)
    jobs.complete(job.id)
    fixture.batches.complete(parent.id)

    with pytest.raises(AssetNotInBatch):
        fixture.batches.create_correction(parent.id, "wrong", [fixture.assets[3]])


def test_an_open_batch_cannot_be_corrected(tmp_path: Path) -> None:
    """Correcting an open batch is not a correction — it is the work.

    Through `require_state`, so the refusal is the same `InvalidTransition` every
    other named-set gate raises: a caller cannot usefully tell "wrong state for
    this move" from "wrong state for this act".
    """
    fixture = Fixture(tmp_path)
    for state in set(BatchState) - {BatchState.COMPLETED}:
        batch_id = fixture.in_state(state)
        with pytest.raises(InvalidTransition):
            fixture.batches.create_correction(batch_id, "too soon")
        assert fixture.batches.get(batch_id).state is state
    fixture.close()


def test_a_correction_pins_the_active_schema_rather_than_the_parents(tmp_path: Path) -> None:
    """The point of correcting under a contract that has moved on.

    Nothing special happens here: the child is an ordinary draft, and approving
    one pins whatever is active. Asserted because it is the behaviour somebody
    would otherwise be tempted to "fix" by copying the parent's pin.
    """
    fixture = Fixture(tmp_path)
    parent = _completed(fixture)
    assert parent.schema_version == 1
    fixture.schemas.create_version(fixture.project.id, [SIGN, LANE])

    child = fixture.batches.create_correction(parent.id, "round two")
    approved = fixture.batches.approve(child.id)

    assert approved.schema_version == 2
    assert fixture.batches.get(parent.id).schema_version == 1


def test_a_correction_of_a_correction_records_its_own_parent(tmp_path: Path) -> None:
    # Lineage is one hop, not a root pointer: each batch names the one it was cut
    # from, and a reader walks the chain if it wants the origin.
    fixture = Fixture(tmp_path)
    parent = _completed(fixture)
    child = fixture.batches.create_correction(parent.id, "round two")
    fixture.batches.approve(child.id)
    (job,) = fixture.batches.jobs(child.id)
    fixture.batches.start(child.id)
    jobs = JobService(fixture.workspace)
    jobs.start(job.id)
    for asset_id in child.asset_ids:
        jobs.mark(job.id, asset_id, AssetProgress.SKIPPED)
    jobs.complete(job.id)
    fixture.batches.complete(child.id)

    # Set at creation and never afterwards: the lifecycle moved the state alone.
    assert fixture.batches.get(child.id).parent_batch_id == parent.id

    grandchild = fixture.batches.create_correction(child.id, "round three")

    assert grandchild.parent_batch_id == child.id
