"""DatasetService: the gate work comes through, and the log of what came through it.

`PROMOTABLE_PROGRESS` is checked *against* `SETTLED_PROGRESS` rather than restated,
so a state added to one and forgotten in the other cannot pass quietly. Assets are
walked to a progress state through `JobService`'s real moves, never by writing rows.
"""

from __future__ import annotations

from datetime import UTC
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from visionset.kernel import (
    AssetNotInDataset,
    BatchImmutable,
    BatchNotComplete,
    BatchNotFound,
    DatasetNotFound,
    ProjectNotFound,
    WorkspaceCorrupt,
)
from visionset.kernel.domain import (
    PROMOTABLE_PROGRESS,
    SETTLED_PROGRESS,
    Annotation,
    AnnotationJob,
    Asset,
    AssetProgress,
    BboxGeometry,
    BySegments,
    Dataset,
    DatasetOperation,
    GeometryType,
    LabelClass,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    JobService,
    ProjectService,
    SchemaService,
    WorkspaceService,
)

SIGN = LabelClass(name="sign", geometries=(GeometryType.BBOX,))

UNANNOTATED = AssetProgress.UNANNOTATED
ANNOTATED = AssetProgress.ANNOTATED
SKIPPED = AssetProgress.SKIPPED
REVIEW_PENDING = AssetProgress.REVIEW_PENDING
ACCEPTED = AssetProgress.ACCEPTED

#: The shortest legal walk from ``unannotated`` to each state.
_ROUTES: dict[AssetProgress, tuple[AssetProgress, ...]] = {
    UNANNOTATED: (),
    ANNOTATED: (ANNOTATED,),
    SKIPPED: (SKIPPED,),
    REVIEW_PENDING: (ANNOTATED, REVIEW_PENDING),
    ACCEPTED: (ANNOTATED, REVIEW_PENDING, ACCEPTED),
}


class Fixture:
    """A workspace whose one batch can be walked to ``completed`` and promoted."""

    def __init__(self, tmp_path: Path, name: str = "ws", *, assets: int = 3) -> None:
        self.workspace = WorkspaceService.init(tmp_path / name)
        self.projects = ProjectService(self.workspace)
        self.schemas = SchemaService(self.workspace)
        self.batches = BatchService(self.workspace)
        self.jobs = JobService(self.workspace)
        self.annotations = AnnotationService(self.workspace)
        self.datasets = DatasetService(self.workspace)
        self.project = self.projects.create(f"{name}-project")
        self.schemas.create_version(self.project.id, [SIGN])
        self.assets = [self._asset(f"{name}-{index}") for index in range(assets)]
        self.batch = self.batches.create(self.project.id, "first", self.assets)

    @property
    def dataset(self) -> Dataset:
        return self.projects.get_dataset(self.project.id)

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

    def working(self, partition: BySegments | None = None) -> list[AnnotationJob]:
        """Approve, open the batch, and start every job: work can happen."""
        self.batches.approve(self.batch.id, partition)
        jobs = self.batches.jobs(self.batch.id)
        self.batches.start(self.batch.id)
        for job in jobs:
            self.jobs.start(job.id)
        return jobs

    def settle(self, job: AnnotationJob, asset_id: UUID, progress: AssetProgress) -> None:
        """Walk one asset to ``progress`` through JobService's real moves."""
        for step in _ROUTES[progress]:
            self.jobs.mark(job.id, asset_id, step)

    def completed(self, *progress: AssetProgress) -> list[AnnotationJob]:
        """One job over the whole batch, each asset settled as named, batch closed."""
        (job,) = self.working()
        for asset_id, state in zip(self.assets, progress, strict=True):
            self.settle(job, asset_id, state)
        self.jobs.complete(job.id)
        self.batches.complete(self.batch.id)
        return [job]

    def member_ids(self) -> list[UUID]:
        return [asset.id for asset in self.datasets.assets(self.dataset.id)]

    def close(self) -> None:
        self.workspace.close()


def _box(asset_id: UUID) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class="sign",
        schema_version=1,
        geometry=BboxGeometry(x=1.0, y=2.0, width=30.0, height=40.0),
        provenance="human",
    )


# --- the domain rule ----------------------------------------------------------


def test_skipped_is_the_one_settled_state_that_is_not_promotable() -> None:
    assert SKIPPED not in PROMOTABLE_PROGRESS
    assert PROMOTABLE_PROGRESS | {SKIPPED} == SETTLED_PROGRESS


# --- the promotion gate -------------------------------------------------------


def test_promoting_a_batch_that_is_not_completed_raises(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)

    def refused(state: str) -> None:
        with pytest.raises(BatchNotComplete, match=state):
            fixture.datasets.promote(fixture.batch.id)
        assert fixture.batches.get(fixture.batch.id).state.value == state
        assert fixture.member_ids() == []
        assert fixture.datasets.changes(fixture.dataset.id) == []

    refused("draft")
    fixture.batches.approve(fixture.batch.id)
    refused("approved")
    fixture.batches.start(fixture.batch.id)
    refused("in_annotation")
    fixture.close()


def test_a_completed_batch_promotes_its_wanted_assets_once(tmp_path: Path) -> None:
    """Annotated and accepted come through, a skip stays behind, and the log records
    mutations, not calls: a second promotion moves nothing and writes nothing.

    Before any of it the trunk is empty in every reading, which is the ordinary
    starting state. ``member_asset_ids`` is the cheap half of ``assets`` and has to
    stay the same answer.
    """
    fixture = Fixture(tmp_path)
    datasets, dataset_id = fixture.datasets, fixture.dataset.id
    assert datasets.get(dataset_id) == fixture.projects.get_dataset(fixture.project.id)
    assert (datasets.changes(dataset_id), datasets.assets(dataset_id)) == ([], [])
    assert datasets.member_asset_ids(dataset_id) == frozenset()
    assert datasets.promoted_asset_ids(fixture.project.id) == frozenset()
    stats = datasets.stats(dataset_id)
    assert stats.dataset_id == dataset_id
    assert (stats.asset_count, stats.annotated_asset_count, stats.annotation_count) == (0, 0, 0)
    assert stats.per_class == ()

    fixture.completed(ACCEPTED, SKIPPED, ANNOTATED)
    kept = [fixture.assets[0], fixture.assets[2]]
    assert [asset.id for asset in datasets.promote(fixture.batch.id, actor="ana")] == kept

    (entry,) = datasets.changes(dataset_id)
    assert entry.operation == DatasetOperation.PROMOTE
    assert entry.subject_ids == [fixture.batch.id, *kept]
    assert entry.actor == "ana"
    assert entry.dataset_id == dataset_id

    assert datasets.promote(fixture.batch.id) == []
    assert datasets.changes(dataset_id) == [entry]
    assert fixture.member_ids() == kept
    assert datasets.member_asset_ids(dataset_id) == set(kept)
    assert datasets.promoted_asset_ids(fixture.project.id) == set(kept)
    fixture.close()


def test_a_batch_of_nothing_but_skips_promotes_nothing_and_logs_nothing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.completed(SKIPPED, SKIPPED, SKIPPED)

    assert fixture.datasets.promote(fixture.batch.id) == []
    assert fixture.member_ids() == []
    assert fixture.datasets.changes(fixture.dataset.id) == []
    fixture.close()


# --- idempotency --------------------------------------------------------------


def test_promoting_an_unrelated_batch_leaves_a_curators_removal_alone(tmp_path: Path) -> None:
    """Promotion is scoped to its own batch: it never reasons about anybody else's."""
    fixture = Fixture(tmp_path)
    fixture.completed(ANNOTATED, ANNOTATED, ANNOTATED)
    fixture.datasets.promote(fixture.batch.id)
    fixture.datasets.remove_asset(fixture.dataset.id, fixture.assets[1])

    elsewhere = fixture.batches.create(fixture.project.id, "second", [fixture.assets[2]])
    fixture.batches.approve(elsewhere.id)
    (job,) = fixture.batches.jobs(elsewhere.id)
    fixture.batches.start(elsewhere.id)
    fixture.jobs.start(job.id)
    fixture.settle(job, fixture.assets[2], ANNOTATED)
    fixture.jobs.complete(job.id)
    fixture.batches.complete(elsewhere.id)

    assert fixture.datasets.promote(elsewhere.id) == []
    assert fixture.member_ids() == [fixture.assets[0], fixture.assets[2]]
    fixture.close()


# --- ordering -----------------------------------------------------------------


def test_membership_follows_the_batch_order_not_the_partition_order(tmp_path: Path) -> None:
    """A segment's turn to be walked must not decide how the trunk reads."""
    fixture = Fixture(tmp_path, assets=4)
    first, second, third, fourth = fixture.assets
    # Segments deliberately out of the batch's own order.
    jobs = fixture.working(BySegments(segments=((third, fourth), (first, second))))
    for job in jobs:
        for asset_id in job.progress:
            fixture.settle(job, asset_id, ANNOTATED)
        fixture.jobs.complete(job.id)
    fixture.batches.complete(fixture.batch.id)

    fixture.datasets.promote(fixture.batch.id)

    assert fixture.member_ids() == [first, second, third, fourth]
    fixture.close()


def test_a_second_batch_appends_rather_than_reshuffles(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.completed(ANNOTATED, ANNOTATED, SKIPPED)
    fixture.datasets.promote(fixture.batch.id)

    later = fixture.batches.create(fixture.project.id, "second", [fixture.assets[2]])
    fixture.batches.approve(later.id)
    (job,) = fixture.batches.jobs(later.id)
    fixture.batches.start(later.id)
    fixture.jobs.start(job.id)
    fixture.settle(job, fixture.assets[2], ANNOTATED)
    fixture.jobs.complete(job.id)
    fixture.batches.complete(later.id)

    fixture.datasets.promote(later.id)

    assert fixture.member_ids() == fixture.assets
    fixture.close()


# --- removal ------------------------------------------------------------------


def test_removing_a_member_takes_it_out_and_the_log_accumulates_oldest_first(
    tmp_path: Path,
) -> None:
    """Promotion is a union against current membership; it has no memory of removals.

    The batch is still `completed`, so re-promoting is the documented way back —
    and it appends rather than restoring the asset to where it used to sit,
    because membership order is the order things arrived.
    """
    fixture = Fixture(tmp_path)
    first, second, third = fixture.assets
    datasets, dataset_id = fixture.datasets, fixture.dataset.id
    fixture.completed(ANNOTATED, ANNOTATED, ANNOTATED)
    datasets.promote(fixture.batch.id)

    assert datasets.remove_asset(dataset_id, first, actor="ana") is True
    assert fixture.member_ids() == [second, third]
    assert datasets.member_asset_ids(dataset_id) == {second, third}

    before = datasets.changes(dataset_id)
    assert [entry.actor for entry in before] == [None, "ana"]
    assert before[1].subject_ids == [first]
    # Something that is not a member — removed already, or never there — is a no-op.
    assert datasets.remove_asset(dataset_id, first) is False
    assert datasets.remove_asset(dataset_id, uuid4()) is False
    assert datasets.changes(dataset_id) == before

    datasets.remove_asset(dataset_id, second)
    assert [asset.id for asset in datasets.promote(fixture.batch.id)] == [first, second]
    assert fixture.member_ids() == [third, first, second]
    assert [entry.operation for entry in datasets.changes(dataset_id)] == [
        DatasetOperation.PROMOTE,
        DatasetOperation.REMOVE_ASSET,
        DatasetOperation.REMOVE_ASSET,
        DatasetOperation.PROMOTE,
    ]
    fixture.close()


def test_removal_takes_membership_and_nothing_else(tmp_path: Path) -> None:
    """The asset, its annotations and its blob all outlive the curation."""
    fixture = Fixture(tmp_path)
    (job,) = fixture.working()
    (stored,) = fixture.annotations.add(job.id, [_box(fixture.assets[0])])
    for asset_id in fixture.assets[1:]:
        fixture.settle(job, asset_id, ANNOTATED)
    fixture.jobs.complete(job.id)
    fixture.batches.complete(fixture.batch.id)
    fixture.datasets.promote(fixture.batch.id)

    fixture.datasets.remove_asset(fixture.dataset.id, fixture.assets[0])

    with fixture.workspace.unit_of_work() as uow:
        asset = uow.assets.get(fixture.assets[0])
    assert asset is not None
    assert fixture.workspace.blob_store.exists(asset.content_hash)
    assert fixture.annotations.get(stored.id) == stored
    fixture.close()


# --- the change log -----------------------------------------------------------


def test_the_log_survives_a_close_and_a_reopen(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.completed(ANNOTATED, SKIPPED, ANNOTATED)
    fixture.datasets.promote(fixture.batch.id, actor="ana")
    fixture.datasets.remove_asset(fixture.dataset.id, fixture.assets[0])
    root, dataset_id, assets = fixture.workspace.root, fixture.dataset.id, fixture.assets
    before = fixture.datasets.changes(dataset_id)
    # SQLite has no zoned DATETIME, so the mapper's ISO round trip matters.
    assert all(entry.occurred_at.utcoffset() == UTC.utcoffset(None) for entry in before)
    fixture.close()

    reopened = WorkspaceService.open(root)
    datasets = DatasetService(reopened)

    assert datasets.changes(dataset_id) == before
    assert [asset.id for asset in datasets.assets(dataset_id)] == [assets[2]]
    reopened.close()


# --- what the trunk does not depend on ----------------------------------------


def test_deleting_a_batch_can_never_reach_the_trunk_or_its_log(tmp_path: Path) -> None:
    """The trunk's provenance is structurally safe, not merely well behaved.

    Promotion needs a ``completed`` batch and a completed batch is not deletable,
    so the batch a change-log entry names is always still there to be read. Another
    batch over the same assets is deletable, and members never hung off it.
    """
    fixture = Fixture(tmp_path)
    fixture.completed(ANNOTATED, ANNOTATED, ANNOTATED)
    fixture.datasets.promote(fixture.batch.id)
    second = fixture.batches.create(fixture.project.id, "second", fixture.assets)

    with pytest.raises(BatchImmutable):
        fixture.batches.delete(fixture.batch.id, confirm=True)
    fixture.batches.delete(second.id, confirm=True)

    assert fixture.member_ids() == fixture.assets
    assert len(fixture.datasets.changes(fixture.dataset.id)) == 1
    fixture.close()


# --- scoping ------------------------------------------------------------------


def test_naming_a_dataset_that_does_not_exist_is_refused(tmp_path: Path) -> None:
    """Every read that takes a dataset id refuses the same way.

    A read that answered emptily instead would be indistinguishable from a real
    dataset nobody has promoted into.
    """
    fixture = Fixture(tmp_path)
    datasets = fixture.datasets
    for call in (
        datasets.get,
        datasets.stats,
        datasets.member_asset_ids,
        datasets.asset_page,
        lambda unknown: datasets.annotations_for(unknown, fixture.assets[0]),
    ):
        with pytest.raises(DatasetNotFound):
            call(uuid4())
    with pytest.raises(ProjectNotFound):
        datasets.promoted_asset_ids(uuid4())
    fixture.close()


def test_another_workspaces_dataset_and_batch_read_as_missing(tmp_path: Path) -> None:
    mine, theirs = Fixture(tmp_path, "mine"), Fixture(tmp_path, "theirs")

    with pytest.raises(DatasetNotFound):
        mine.datasets.get(theirs.dataset.id)
    with pytest.raises(DatasetNotFound):
        mine.datasets.remove_asset(theirs.dataset.id, theirs.assets[0])
    theirs.completed(ANNOTATED, ANNOTATED, ANNOTATED)
    with pytest.raises(BatchNotFound):
        mine.datasets.promote(theirs.batch.id)

    mine.close()
    theirs.close()


def test_a_member_whose_asset_vanished_is_corruption_not_a_short_dataset(
    tmp_path: Path,
) -> None:
    """`dataset_member.asset_id` cascades, so this needs the guarantee switched off.

    Which is the point: a dataset that quietly holds less than it says would build a
    Release that is short, with nothing anywhere saying why.
    """
    fixture = Fixture(tmp_path)
    fixture.completed(ANNOTATED, ANNOTATED, ANNOTATED)
    fixture.datasets.promote(fixture.batch.id)
    dataset_id = fixture.dataset.id

    store = fixture.workspace.metadata_store
    with store.engine.begin() as connection:  # type: ignore[attr-defined]
        connection.execute(text("PRAGMA foreign_keys = OFF"))
        connection.execute(
            text(
                "INSERT INTO dataset_member (id, dataset_id, asset_id) "
                "VALUES (:id, :dataset_id, :asset_id)"
            ),
            {"id": uuid4().hex, "dataset_id": dataset_id.hex, "asset_id": uuid4().hex},
        )

    with pytest.raises(WorkspaceCorrupt, match="not stored"):
        fixture.datasets.assets(dataset_id)
    fixture.close()


# --- stats: what the trunk holds, counted -------------------------------------


def test_stats_count_the_members_their_labels_and_each_class_used(tmp_path: Path) -> None:
    """Four boxes on one asset and four across four are the same total, not the same data,
    so each class carries both numbers.

    Classes come back in name order whatever the walk visited first, a class nobody used
    is absent, and a member carrying no labels is legitimate.
    """
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(
        fixture.project.id,
        [
            LabelClass(name=name, geometries=(GeometryType.BBOX,))
            for name in ("sign", "alpha", "unused")
        ],
    )
    (job,) = fixture.working()
    crowded, mixed, bare = fixture.assets
    alpha = _box(mixed).model_copy(update={"label_class": "alpha"})
    fixture.annotations.add(job.id, [_box(crowded) for _ in range(4)])
    fixture.annotations.add(job.id, [_box(mixed), alpha])
    fixture.jobs.mark(job.id, bare, ANNOTATED)
    fixture.jobs.complete(job.id)
    fixture.batches.complete(fixture.batch.id)
    fixture.datasets.promote(fixture.batch.id)

    def counted() -> tuple[object, ...]:
        stats = fixture.datasets.stats(fixture.dataset.id)
        return (
            (stats.asset_count, stats.annotated_asset_count, stats.annotation_count),
            [(one.label_class, one.annotations, one.assets) for one in stats.per_class],
        )

    assert counted() == ((3, 2, 6), [("alpha", 1, 1), ("sign", 5, 2)])
    fixture.datasets.remove_asset(fixture.dataset.id, crowded)
    assert counted() == ((2, 1, 2), [("alpha", 1, 1), ("sign", 1, 1)])
    fixture.close()


# --- who is in the trunk, asked cheaply ---------------------------------------
#
# `member_asset_ids` exists because promotion was unobservable: the batch stays
# `completed`, so nothing on a batch read moved when its assets entered the
# dataset, and three different outcomes looked identical to a client. The wire's
# `promoted_asset_count` is an intersection against this set.


# --- reading the trunk page by page -------------------------------------------


LANE = LabelClass(name="lane", geometries=(GeometryType.BBOX,))


def _lane(asset_id: UUID) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class="lane",
        schema_version=2,
        geometry=BboxGeometry(x=5.0, y=6.0, width=7.0, height=8.0),
        provenance="model",
        model_ref="detector",
        confidence=0.5,
    )


def test_the_asset_page_counts_each_members_labels_and_names_their_classes(
    tmp_path: Path,
) -> None:
    """Two signs and a lane on one asset is three labels of two classes, the classes
    sorted by name; a member nobody labeled is zero of nothing."""
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN, LANE])
    (job,) = fixture.working()
    first, second, third = fixture.assets
    fixture.annotations.add(job.id, [_box(first), _box(first), _lane(first)])
    fixture.annotations.add(job.id, [_box(second)])
    fixture.jobs.mark(job.id, third, ANNOTATED)
    fixture.jobs.complete(job.id)
    fixture.batches.complete(fixture.batch.id)
    fixture.datasets.promote(fixture.batch.id)

    page, total = fixture.datasets.asset_page(fixture.dataset.id)

    assert total == 3
    assert [
        (one.asset.id, one.annotation_count, one.label_classes, one.class_counts) for one in page
    ] == [
        (first, 3, ("lane", "sign"), (("lane", 1), ("sign", 2))),
        (second, 1, ("sign",), (("sign", 1),)),
        (third, 0, (), ()),
    ]
    fixture.close()


def test_the_asset_page_windows_the_trunk_and_names_each_members_promotion(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    fixture.completed(ANNOTATED, ANNOTATED, ANNOTATED)
    fixture.datasets.promote(fixture.batch.id)
    (entry,) = fixture.datasets.changes(fixture.dataset.id)

    page, total = fixture.datasets.asset_page(fixture.dataset.id, limit=2, offset=1)

    assert total == 3
    assert [one.asset.id for one in page] == fixture.assets[1:3]
    assert {(one.promoted_by_batch_id, one.promoted_at) for one in page} == {
        (fixture.batch.id, entry.occurred_at)
    }
    assert fixture.datasets.asset_page(fixture.dataset.id, offset=99) == ([], 3)
    fixture.close()


# --- reading one member's labels ---------------------------------------------


def test_a_members_annotations_are_everything_drawn_on_it(tmp_path: Path) -> None:
    """Job-agnostic: a label hangs off its asset, so the trunk's view of an asset
    is every label on it, in the order they were added."""
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN, LANE])
    (job,) = fixture.working()
    first, *rest = fixture.assets
    fixture.annotations.add(job.id, [_box(first), _lane(first)])
    for asset_id in rest:
        fixture.jobs.mark(job.id, asset_id, ANNOTATED)
    fixture.jobs.complete(job.id)
    fixture.batches.complete(fixture.batch.id)
    fixture.datasets.promote(fixture.batch.id)

    found = fixture.datasets.annotations_for(fixture.dataset.id, first)

    assert [one.label_class for one in found] == ["sign", "lane"]
    assert fixture.datasets.annotations_for(fixture.dataset.id, rest[0]) == []
    fixture.close()


def test_the_annotations_of_an_asset_outside_the_trunk_are_refused(tmp_path: Path) -> None:
    """An asset the project holds but the trunk does not — skipped, or removed by a
    curator — reads as not in the dataset, not as a missing asset."""
    fixture = Fixture(tmp_path)
    fixture.completed(ANNOTATED, SKIPPED, ANNOTATED)
    fixture.datasets.promote(fixture.batch.id)
    skipped = fixture.assets[1]

    with pytest.raises(AssetNotInDataset):
        fixture.datasets.annotations_for(fixture.dataset.id, skipped)
    with pytest.raises(AssetNotInDataset):
        fixture.datasets.annotations_for(fixture.dataset.id, uuid4())
    fixture.close()


def test_the_asset_page_narrows_by_class_and_membership_and_total_follows(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN, LANE])
    (job,) = fixture.working()
    first, second, third = fixture.assets
    fixture.annotations.add(job.id, [_box(first), _lane(first)])
    fixture.annotations.add(job.id, [_box(second)])
    fixture.jobs.mark(job.id, third, ANNOTATED)
    fixture.jobs.complete(job.id)
    fixture.batches.complete(fixture.batch.id)
    fixture.datasets.promote(fixture.batch.id)
    service = fixture.datasets

    lanes, lane_total = service.asset_page(fixture.dataset.id, label_classes=["lane"])
    both, both_total = service.asset_page(fixture.dataset.id, label_classes=["lane", "sign"])
    named, named_total = service.asset_page(fixture.dataset.id, only=frozenset({second, third}))
    paged, paged_total = service.asset_page(
        fixture.dataset.id, label_classes=["sign"], limit=1, offset=1
    )

    assert ([one.asset.id for one in lanes], lane_total) == ([first], 1)
    assert both_total == 2 and [one.asset.id for one in both] == [first, second]
    assert ([one.asset.id for one in named], named_total) == ([second, third], 2)
    assert ([one.asset.id for one in paged], paged_total) == ([second], 2)
    fixture.close()


def test_the_asset_page_name_filter_ignores_case_and_matches_the_file_name_only(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    fixture.completed(ANNOTATED, ANNOTATED, ANNOTATED)
    fixture.datasets.promote(fixture.batch.id)
    uri = fixture.datasets.assets(fixture.dataset.id)[0].uri
    name = uri.replace("\\", "/").rsplit("/", 1)[-1]
    directory = uri[: len(uri) - len(name)]

    by_name, total = fixture.datasets.asset_page(fixture.dataset.id, name=name.upper())

    assert total >= 1 and fixture.assets[0] in [one.asset.id for one in by_name]
    if directory:
        assert fixture.datasets.asset_page(fixture.dataset.id, name=directory) == ([], 0)
    fixture.close()
