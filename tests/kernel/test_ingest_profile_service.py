"""IngestProfileService: what an attempt read, and what is known of a batch before annotation."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from PIL import Image
from tests.fixtures.media import write_corrupt_image, write_image, write_images
from tests.fixtures.store_reads import executed_statements
from tests.fixtures.workspace_state import blob_hashes, dump
from tests.kernel.test_analytics_similarity import APART, NEAR, NEAR_TOO, Chosen
from tests.kernel.test_curation_view_storage import _before, _schema, _upgraded
from tests.kernel.test_embedding import MODEL, REV2
from tests.kernel.test_image_signals import SCAN
from tests.kernel.test_video_import_service import _frame

from visionset.kernel import BatchNotFound, IngestJobNotFound
from visionset.kernel.adapters import SqliteDatabaseArchive
from visionset.kernel.adapters.revision_runner import packaged_chain
from visionset.kernel.domain import (
    PROFILE_MAX_SAMPLES,
    AnnotationJob,
    Asset,
    AssetProgress,
    BatchGapCode,
    BatchState,
    BboxGeometry,
    BySize,
    DatasetMember,
    EmbeddingModel,
    EmbeddingSubject,
    EvidenceStatus,
    FrameOccurrence,
    GeometryType,
    ImageFormat,
    ImageSignalCode,
    IngestAttemptKind,
    IngestAttemptProfile,
    IngestBatchProfile,
    IngestEntryOutcome,
    IngestFailureKind,
    IngestJob,
    IngestResult,
    IngestState,
    LabelClass,
    NotRecordedReason,
    VideoImportState,
    VideoMetadata,
    asset_embedding_key,
)
from visionset.kernel.domain import Annotation as Label
from visionset.kernel.services import (
    AnnotationService,
    BackupService,
    BatchService,
    EmbeddingService,
    ImageMeasurementService,
    IngestProfileService,
    IngestService,
    JobService,
    ProjectService,
    SchemaService,
    SourceService,
    VideoImportService,
    WorkspaceService,
    _analytics_similarity,
    image_measurement_service,
    ingest_profile_service,
)

NEW, REUSED, REPEATED = "new", "reused", "repeated"


class World:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.root = tmp_path / "ws"
        self.workspace = WorkspaceService.init(self.root)
        self.projects = ProjectService(self.workspace)
        self.project = self.projects.create("roads")
        self.batches = BatchService(self.workspace)
        self.ingests = IngestService(self.workspace)
        self.imports = VideoImportService(self.workspace)
        self.profiles = IngestProfileService(self.workspace)

    def folder(self, name: str, count: int = 0, first_seed: int = 0) -> Path:
        folder = self.tmp_path / name
        folder.mkdir(exist_ok=True)
        write_images(folder, count=count, first_seed=first_seed)
        return folder

    def ingest(self, folder: Path, **knobs: object) -> IngestResult:
        source = SourceService(self.workspace).register_images(self.project.id, folder)
        return self.ingests.ingest(source.id, **knobs)  # type: ignore[arg-type]

    def clip(self, *seeds: int, commit: bool = True, **knobs: object) -> UUID:
        """A video import of one frame per seed; equal seeds are equal frames."""
        session = self.imports.start(
            self.project.id,
            display_name="clip.webm",
            metadata=VideoMetadata(
                width=16, height=12, fps=30.0, duration_seconds=float(len(seeds)), codec="vp9"
            ),
            extraction_fps=1.0,
            materializer="test",
            **knobs,  # type: ignore[arg-type]
        )
        self.imports.append_frames(
            session.id, [_frame(at, seed=seed) for at, seed in enumerate(seeds)]
        )
        if commit:
            self.imports.commit(session.id)
        return session.id

    def items(self, attempt_id: UUID) -> list[tuple[str, str, bool]]:
        """Every recorded item: its name, its outcome, and whether its asset is still stored."""
        page = self.profiles.inputs(attempt_id, limit=200)
        return [
            (one.name, one.outcome.value, one.asset_id is not None)
            for one in page.items
            if one.failure is None
        ]

    def open_job(self, batch_id: UUID) -> AnnotationJob:
        SchemaService(self.workspace).create_version(
            self.project.id, [LabelClass(name="car", geometries=(GeometryType.BBOX,))]
        )
        self.batches.approve(batch_id)
        (job,) = self.batches.jobs(batch_id)
        self.batches.start(batch_id)
        JobService(self.workspace).start(job.id)
        return job

    def embed(self, vectors: dict[UUID, list[float]], model: EmbeddingModel = MODEL) -> None:
        with self.workspace.unit_of_work() as uow:
            assets = uow.assets.get_many(list(vectors))
        keyed = {
            asset_embedding_key(assets[one].content_hash, model): vector
            for one, vector in vectors.items()
        }
        EmbeddingService(self.workspace).embed(
            self.project.id,
            [EmbeddingSubject.of_asset(one) for one in vectors],
            model,
            Chosen(keyed),
        )

    def measure(self, *asset_ids: UUID) -> None:
        """Keep the measurements of these assets, as a pass over a dataset holding them does."""
        dataset = self.projects.get_dataset(self.project.id)
        with self.workspace.unit_of_work() as uow:
            for asset_id in asset_ids:
                uow.dataset_members.add(DatasetMember(dataset_id=dataset.id, asset_id=asset_id))
        ImageMeasurementService(self.workspace).measure(dataset.id)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.workspace.close()


def _counts(profile: IngestAttemptProfile) -> tuple[int | None, ...]:
    items = profile.items
    return (items.total, items.new, items.reused, items.repeated, items.unique_assets)


def _box(asset_id: UUID, **knobs: object) -> Label:
    knobs.setdefault("provenance", "human")
    return Label(
        asset_id=asset_id,
        label_class="car",
        schema_version=1,
        geometry=BboxGeometry(x=1, y=1, width=4, height=4),
        **knobs,  # type: ignore[arg-type]
    )


# --- attempts -------------------------------------------------------------------------------


def test_a_folder_read_twice_is_new_once_and_reused_after(world: World) -> None:
    folder = world.folder("one", 3)
    first = world.ingest(folder)
    write_image(folder / "z.png", seed=9)
    second = world.ingest(folder)

    told = world.profiles.attempt(first.job_id)
    assert (told.kind, told.state) == (IngestAttemptKind.INGEST_JOB, IngestState.COMPLETED)
    assert (told.source_name, told.batch_id) == ("one", first.batch_id)
    assert (told.entries.offered, told.entries.read, told.entries.failed) == (3, 3, 0)
    assert _counts(told) == (3, 3, 0, 0, 3)
    assert told.occurrences.count is None and told.occurrences.reason is not None

    again = world.profiles.attempt(second.job_id)
    assert _counts(again) == (4, 1, 3, 0, 4)
    assert again.items.new == second.created
    assert [kind for _, kind, _ in world.items(second.job_id)] == [REUSED] * 3 + [NEW]


def test_two_identical_files_in_one_folder_are_one_asset_and_a_repeat(world: World) -> None:
    folder = world.folder("twins")
    for name in ("a.png", "b.png"):
        write_image(folder / name, seed=1)

    run = world.ingest(folder)

    assert _counts(world.profiles.attempt(run.job_id)) == (2, 1, 0, 1, 1)
    page = world.profiles.inputs(run.job_id)
    assert [(one.position, one.name, one.outcome.value) for one in page.items] == [
        (0, "a.png", NEW),
        (1, "b.png", REPEATED),
    ]
    assert {one.asset_id for one in page.items} == set(run.asset_ids)


def test_a_partly_failed_run_tells_each_kind_apart_and_pages_what_it_could_not_read(
    world: World,
) -> None:
    folder = world.folder("mixed", 2)
    (folder / "sub").mkdir()
    (folder / "notes.txt").write_text("no image")
    write_corrupt_image(folder / "bad.png")

    run = world.ingest(folder)

    entries = world.profiles.attempt(run.job_id).entries
    assert (entries.offered, entries.processed, entries.read) == (5, 5, 2)
    assert (entries.failed, entries.skipped) == (2, 1)
    kinds = entries.failed_by_kind
    assert (kinds.unsupported, kinds.corrupt, kinds.unreadable) == (1, 1, 0)

    def names(outcome: IngestEntryOutcome | None, limit: int = 50, offset: int = 0) -> list[str]:
        page = world.profiles.inputs(run.job_id, outcome=outcome, limit=limit, offset=offset)
        assert page.recorded
        return [one.name for one in page.items]

    whole = names(None)
    assert whole == ["frame_000.png", "frame_001.png", "bad.png", "notes.txt", "sub"]
    assert [name for at in range(0, 6, 2) for name in names(None, 2, at)] == whole
    assert [name for at in range(5) for name in names(None, 1, at)] == whole
    assert names(IngestEntryOutcome.NEW) == whole[:2]
    assert names(IngestEntryOutcome.REUSED) == []
    assert names(IngestEntryOutcome.FAILED) == ["bad.png", "notes.txt"]
    assert names(IngestEntryOutcome.SKIPPED) == ["sub"]
    (skipped,) = world.profiles.inputs(run.job_id, outcome=IngestEntryOutcome.SKIPPED).items
    assert skipped.failure is IngestFailureKind.SKIPPED and skipped.reason
    assert (skipped.position, skipped.asset_id) == (None, None)
    assert str(world.tmp_path) not in world.profiles.inputs(run.job_id).model_dump_json()


def test_a_failed_run_records_nothing_until_it_is_resumed(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = world.folder("one", 2)
    (folder / "sub").mkdir()

    def dies(*_: object) -> None:
        raise RuntimeError("interrupted")

    with monkeypatch.context() as patched:
        patched.setattr(IngestService, "_materialize", dies)
        with pytest.raises(RuntimeError):
            world.ingest(folder)
    source = SourceService(world.workspace).list(world.project.id)[0]
    (job,) = world.ingests.list(source.id)

    failed = world.profiles.attempt(job.id)
    assert failed.state is IngestState.FAILED
    assert (failed.items.recorded, failed.items.total) == (False, None)
    assert failed.items.not_recorded_reason is NotRecordedReason.NOT_FINISHED
    page = world.profiles.inputs(job.id)
    assert (page.recorded, page.total) == (False, 1)
    assert [one.name for one in page.items] == ["sub"]

    resumed = world.ingests.resume(job.id)
    told = world.profiles.attempt(job.id)
    assert _counts(told) == (2, 0, 2, 0, 2)
    assert told.items.new == resumed.created


def test_a_run_that_has_not_listed_its_source_says_so(world: World) -> None:
    source = SourceService(world.workspace).register_images(
        world.project.id, world.folder("one", 1)
    )
    job = world.ingests.enqueue(source.id)
    told = world.profiles.attempt(job.id)
    assert told.entries.offered is None and told.entries.reason is not None
    assert told.items.not_recorded_reason is NotRecordedReason.NOT_FINISHED


def test_a_run_with_no_batch_is_recorded_and_so_is_one_that_read_nothing(world: World) -> None:
    folder = world.folder("one", 2)
    world.ingest(folder)
    unbatched = world.ingest(folder)
    assert unbatched.batch_id is None
    assert _counts(world.profiles.attempt(unbatched.job_id)) == (2, 0, 2, 0, 2)

    empty = world.ingest(world.folder("empty"))
    told = world.profiles.attempt(empty.job_id)
    assert told.items.recorded and _counts(told) == (0, 0, 0, 0, 0)
    assert told.entries.offered == 0


def test_an_animation_is_one_entry_and_an_item_per_frame(world: World) -> None:
    folder = world.folder("animated")
    frames = [Image.new("RGB", (16, 12), color) for color in ("red", "blue", "red")]
    frames[0].save(folder / "a.gif", save_all=True, append_images=frames[1:], duration=100)

    run = world.ingest(folder)

    told = world.profiles.attempt(run.job_id)
    assert (told.entries.offered, told.entries.read) == (1, 1)
    assert _counts(told) == (3, 2, 0, 1, 2)
    assert world.items(run.job_id) == [
        ("a.gif#frame=0", NEW, True),
        ("a.gif#frame=1", NEW, True),
        ("a.gif#frame=2", REPEATED, True),
    ]


def test_a_video_import_records_each_position_against_what_the_project_held(world: World) -> None:
    earlier = world.clip(0, 1)
    later = world.clip(1, 5, 5, 0)

    told = world.profiles.attempt(later)
    assert (told.kind, told.state) == (IngestAttemptKind.VIDEO_IMPORT, VideoImportState.COMMITTED)
    assert (told.entries.offered, told.entries.read, told.entries.failed) == (4, 4, 0)
    assert _counts(told) == (4, 1, 2, 1, 3)
    assert told.occurrences.count == 4
    assert [(name, kind) for name, kind, _ in world.items(later)] == [
        ("clip.webm#frame=0", REUSED),
        ("clip.webm#frame=1", NEW),
        ("clip.webm#frame=2", REPEATED),
        ("clip.webm#frame=3", REUSED),
    ]
    assert _counts(world.profiles.attempt(earlier)) == (2, 2, 0, 0, 2)
    assert told.batch_id is not None
    arrival = world.profiles.batch(told.batch_id).arrival
    assert (arrival.new, arrival.reused, arrival.unknown) == (1, 2, 0)


def test_an_open_or_aborted_import_records_nothing_and_an_abort_forgets_its_count(
    world: World,
) -> None:
    session = world.clip(0, 1, commit=False)
    opened = world.profiles.attempt(session)
    assert (opened.state, opened.entries.read) == (VideoImportState.OPEN, 2)
    assert opened.items.not_recorded_reason is NotRecordedReason.NOT_FINISHED
    assert opened.occurrences.count is None

    world.imports.abort(session)
    aborted = world.profiles.attempt(session)
    assert aborted.state is VideoImportState.ABORTED
    assert (aborted.entries.offered, aborted.entries.read) == (2, None)
    assert aborted.entries.reason is not None and not aborted.items.recorded


def test_an_older_run_is_unknown_and_never_zero(world: World) -> None:
    run = world.ingest(world.folder("one", 2))
    video = world.clip(7, 8)
    _write(world, "DELETE FROM ingest_input")

    for attempt_id in (run.job_id, video):
        told = world.profiles.attempt(attempt_id)
        assert told.items.not_recorded_reason is NotRecordedReason.OLDER_RUN
        assert _counts(told) == (None,) * 5 and told.items.assets_deleted_since is None
        page = world.profiles.inputs(attempt_id)
        assert (page.recorded, page.total, page.items) == (False, 0, ())
    assert run.batch_id is not None
    arrival = world.profiles.batch(run.batch_id).arrival
    assert (arrival.new, arrival.reused, arrival.unknown) == (0, 0, 2)


def test_deleting_the_batch_and_its_assets_keeps_the_record_of_the_run(world: World) -> None:
    folder = world.folder("one", 2)
    write_image(folder / "twin.png", seed=0)
    run = world.ingest(folder)
    assert run.batch_id is not None
    world.batches.delete(run.batch_id, confirm=True)

    told = world.profiles.attempt(run.job_id)
    assert told.batch_id is None
    assert _counts(told) == (3, 2, 0, 1, 2)
    assert told.items.assets_deleted_since == 2
    assert {stored for _, _, stored in world.items(run.job_id)} == {False}


def test_an_asset_deleted_just_before_the_run_completes_does_not_fail_it(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    land = IngestService._land

    def then_deleted(self: IngestService, *args: object, **knobs: object) -> object:
        assets, batch = land(self, *args, **knobs)  # type: ignore[arg-type]
        with self._workspace.unit_of_work() as uow:
            uow.assets.delete(assets[0].id)
        return assets, batch

    monkeypatch.setattr(IngestService, "_land", then_deleted)
    run = world.ingest(world.folder("one", 2))

    assert [stored for _, _, stored in world.items(run.job_id)] == [False, True]
    assert world.profiles.attempt(run.job_id).items.assets_deleted_since == 1


def test_an_unknown_id_is_refused_as_neither_kind_of_attempt(world: World) -> None:
    with pytest.raises(IngestJobNotFound, match="neither an ingest job nor a video import"):
        world.profiles.attempt(uuid4())
    with pytest.raises(IngestJobNotFound):
        world.profiles.inputs(uuid4())
    with pytest.raises(BatchNotFound):
        world.profiles.batch(uuid4())


def test_another_workspaces_attempt_is_not_found(world: World, tmp_path: Path) -> None:
    run = world.ingest(world.folder("one", 1))
    (tmp_path / "elsewhere").mkdir()
    with (
        WorkspaceService.init(tmp_path / "elsewhere" / "ws") as other,
        pytest.raises(IngestJobNotFound),
    ):
        IngestProfileService(other).attempt(run.job_id)


@pytest.mark.parametrize("knobs", [{"limit": 0}, {"limit": 201}, {"offset": -1}])
def test_a_page_outside_its_bounds_is_refused(world: World, knobs: dict[str, int]) -> None:
    run = world.ingest(world.folder("one", 1))
    with pytest.raises(ValueError):
        world.profiles.inputs(run.job_id, **knobs)


# --- batches --------------------------------------------------------------------------------


def test_a_batch_tells_what_it_holds_and_where_it_came_from(world: World) -> None:
    folder = world.folder("one", 2)
    write_image(folder / "wide.jpg", size=(64, 16), seed=5)
    run = world.ingest(folder, group_label="morning")
    assert run.batch_id is not None
    world.clip(0, 0, batch_id=run.batch_id)
    more = world.ingest(world.folder("two", 1, first_seed=20), batch_id=run.batch_id)
    by_hand = world.ingest(world.folder("three", 1, first_seed=30))
    world.batches.add_assets(run.batch_id, by_hand.asset_ids)

    told = world.profiles.batch(run.batch_id)

    held = told.batch
    assert (held.assets, held.images, held.point_clouds) == (6, 6, 0)
    assert [(one.format, one.count) for one in held.formats] == [
        (ImageFormat.PNG, 4),
        (ImageFormat.JPEG, 2),
    ]
    sizes = held.dimensions
    assert sum(one.count for one in sizes.sizes) == 6 and (sizes.other, sizes.unrecorded) == (0, 0)
    assert sizes.distinct == len(sizes.sizes) == 3
    assert (sizes.max_width, sizes.min_width) == (64, 16)
    assert (held.occurrences, held.occurrence_assets) == (2, 1)
    assert told.arrival.model_dump() == {"new": 5, "reused": 0, "unknown": 1}
    assert {one.name: (one.first_seen, one.seen) for one in told.sources.items} == {
        "one": (3, 3),
        "clip.webm": (1, 1),
        "two": (1, 1),
        "three": (1, 1),
    }
    assert {one.id for one in told.attempts.items} >= {run.job_id, more.job_id}
    assert told.attempts.total == 3
    assert told.project.model_dump() == {
        "assets": 6,
        "batches": 2,
        "sources": 4,
        "also_in_other_batches": 1,
    }


def test_a_batchs_attempts_say_nothing_of_what_failed(world: World) -> None:
    """#452: a run's failures belong to the run, and only its own profile tells them."""
    folder = world.folder("one", 1)
    (folder / "secret-notes.txt").write_text("no image")
    run = world.ingest(folder)
    assert run.batch_id is not None

    told = world.profiles.batch(run.batch_id).model_dump(mode="json")

    assert told["attempts"]["items"] == [
        {"id": str(run.job_id), "kind": "ingest_job", "state": "completed"}
    ]
    assert "secret-notes" not in str(told) and "fail" not in str(told)


def test_an_unfinished_or_failed_job_aimed_at_the_batch_is_no_part_of_its_profile(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = world.ingest(world.folder("one", 2))
    assert run.batch_id is not None
    before = world.profiles.batch(run.batch_id)
    source = SourceService(world.workspace).register_images(
        world.project.id, world.folder("two", 1, first_seed=9)
    )

    pending = world.ingests.enqueue(source.id, batch_id=run.batch_id)
    assert pending.batch_id == run.batch_id
    after = world.profiles.batch(run.batch_id)
    assert (after.attempts, after.revision) == (before.attempts, before.revision)

    def dies(*_: object) -> None:
        raise RuntimeError("interrupted")

    with monkeypatch.context() as patched:
        patched.setattr(IngestService, "_materialize", dies)
        with pytest.raises(RuntimeError):
            world.ingests.resume(pending.id)
    assert world.ingests.get(pending.id).state is IngestState.FAILED
    after = world.profiles.batch(run.batch_id)
    assert (after.attempts, after.revision) == (before.attempts, before.revision)

    world.ingests.resume(pending.id)
    done = world.profiles.batch(run.batch_id)
    assert [one.id for one in done.attempts.items] == [run.job_id, pending.id]
    assert done.revision != before.revision


def test_a_reused_asset_is_unknown_while_a_run_that_filled_the_batch_kept_no_record(
    world: World,
) -> None:
    folder = world.folder("one", 2)
    older = world.ingest(folder)
    assert older.batch_id is not None
    _write(world, "DELETE FROM ingest_input")
    write_image(folder / "z.png", seed=9)
    world.ingest(folder, batch_id=older.batch_id)

    told = world.profiles.batch(older.batch_id)

    assert told.arrival.model_dump() == {"new": 1, "reused": 0, "unknown": 2}
    assert [(one.name, one.seen) for one in told.sources.items] == [("one", 3)]

    empty = world.ingest(world.folder("empty"), batch_name="later")
    later = world.ingest(folder, batch_name="later")
    assert empty.batch_id is None and later.batch_id is not None
    arrival = world.profiles.batch(later.batch_id).arrival
    assert arrival.model_dump() == {"new": 0, "reused": 3, "unknown": 0}


def test_a_profile_reads_no_failure_report(world: World) -> None:
    run = world.ingest(world.folder("one", 2))
    assert run.batch_id is not None
    world.ingest(world.folder("two", 1, first_seed=9))
    _write(world, "UPDATE ingest_job SET failures = 'no report' WHERE id <> ?", run.job_id.hex)

    with executed_statements() as statements:
        world.profiles.batch(run.batch_id)

    counted = "json_array_length(ingest_job.failures)"
    assert sum(counted in one for one in statements) == 1
    assert not any("failures" in one.replace(counted, "") for one in statements)


def _write(world: World, statement: str, *values: object) -> None:
    connection = sqlite3.connect(world.root / "visionset.db")
    with connection:
        assert connection.execute(statement, values).rowcount
    connection.close()


def _gap(told: IngestBatchProfile, code: BatchGapCode) -> tuple[int, int, bool]:
    (one,) = [gap for gap in told.gaps if gap.code is code]
    return one.count, len(one.asset_ids), one.truncated


def test_gaps_count_every_asset_and_sample_a_few(world: World) -> None:
    run = world.ingest(world.folder("one", 4))
    assert run.batch_id is not None
    with world.workspace.unit_of_work() as uow:
        first, second, *_ = [uow.assets.get(one) for one in run.asset_ids]
        assert first is not None and second is not None
        bare = {"thumbnail_hash": None, "ingested_at": None, "source_id": None}
        uow.assets.update(first.model_copy(update=bare))
        uow.assets.update(second.model_copy(update={"group_label": "scene"}))

    told = world.profiles.batch(run.batch_id, max_samples=2)

    assert _gap(told, BatchGapCode.NO_PREVIEW) == (1, 1, False)
    assert _gap(told, BatchGapCode.NO_ARRIVAL_TIME) == (1, 1, False)
    assert _gap(told, BatchGapCode.NO_SOURCE) == (1, 1, False)
    assert _gap(told, BatchGapCode.NO_CAPTURE_GROUP) == (3, 2, True)
    assert _gap(told, BatchGapCode.NO_FRAME_TIMESTAMP) == (0, 0, False)
    for wrong in (0, PROFILE_MAX_SAMPLES + 1):
        with pytest.raises(ValueError):
            world.profiles.batch(run.batch_id, max_samples=wrong)


def test_a_video_frame_with_no_time_is_a_gap_and_a_still_is_not(world: World) -> None:
    session = world.imports.get(world.clip(0, 1))
    assert session.batch_id is not None
    still = world.ingest(world.folder("one", 1))
    world.batches.add_assets(session.batch_id, still.asset_ids)
    with world.workspace.unit_of_work() as uow:
        frame = uow.frame_occurrences.list(session.source_id)[0]
        uow.frame_occurrences.update(frame.model_copy(update={"timestamp": None}))
    told = world.profiles.batch(session.batch_id)
    assert _gap(told, BatchGapCode.NO_FRAME_TIMESTAMP) == (1, 1, False)


def test_unlabeled_reviewed_empty_and_skipped_are_told_apart(world: World) -> None:
    run = world.ingest(world.folder("one", 5))
    assert run.batch_id is not None
    before = world.profiles.batch(run.batch_id)
    assert (before.labels.unreviewed, before.labels.reviewed_empty) == (5, 0)
    assert "does not mean" in before.labels.note

    job = world.open_job(run.batch_id)
    labeled, empty, skipped, guessed, _ = run.asset_ids
    AnnotationService(world.workspace).add(job.id, [_box(labeled)])
    jobs = JobService(world.workspace)
    jobs.mark(job.id, empty, AssetProgress.ANNOTATED)
    jobs.mark(job.id, skipped, AssetProgress.SKIPPED)
    with world.workspace.unit_of_work() as uow:
        uow.annotations.add(
            _box(guessed, provenance="model", model_ref="m", confidence=0.4, job_id=job.id)
        )

    told = world.profiles.batch(run.batch_id)

    labels = told.labels
    assert (labels.labeled, labels.reviewed_empty, labels.unreviewed) == (1, 1, 3)
    assert labels.skipped == 1
    assert told.revision != before.revision
    other = world.batches.create(world.project.id, "other", [skipped, labeled])
    elsewhere = world.profiles.batch(other.id).labels
    assert (elsewhere.labeled, elsewhere.unreviewed, elsewhere.skipped) == (1, 1, 0)


def test_an_image_emptied_and_then_skipped_is_not_profiled_as_reviewed_empty(world: World) -> None:
    run = world.ingest(world.folder("one", 1))
    assert run.batch_id is not None
    (asset_id,) = run.asset_ids
    job = world.open_job(run.batch_id)
    annotations, jobs = AnnotationService(world.workspace), JobService(world.workspace)
    annotations.add(job.id, [_box(asset_id)])
    jobs.complete(job.id)
    world.batches.complete(run.batch_id)
    correction = world.batches.create_correction(run.batch_id, "fix", [])
    world.batches.approve(correction.id)
    (again,) = world.batches.jobs(correction.id)
    world.batches.start(correction.id)
    jobs.start(again.id)
    (label,) = annotations.for_asset(again.id, asset_id)
    annotations.delete(again.id, [label.id])
    jobs.mark(again.id, asset_id, AssetProgress.SKIPPED)
    jobs.complete(again.id)
    world.batches.complete(correction.id)

    labels = world.profiles.batch(run.batch_id).labels
    assert (labels.reviewed_empty, labels.unreviewed) == (0, 1)


def test_pixel_evidence_is_missing_partial_then_available_and_never_decoded(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = world.folder("one", 2)
    write_image(folder / "tiny.png", size=(20, 10), seed=8)
    run = world.ingest(folder)
    assert run.batch_id is not None
    none = world.profiles.batch(run.batch_id).pixels
    assert (none.status, none.total, none.measured) == (EvidenceStatus.MISSING, 3, 0)
    assert none.unmeasured == 3 and none.signals == ()

    world.measure(run.asset_ids[2])

    def decoded(*_: object, **__: object) -> None:
        raise AssertionError("a profile decodes nothing")

    monkeypatch.setattr(ImageMeasurementService, "decode", decoded)
    some = world.profiles.batch(run.batch_id).pixels
    assert (some.status, some.measured, some.unmeasured) == (EvidenceStatus.PARTIAL, 1, 2)
    small = next(one for one in some.signals if one.code == ImageSignalCode.IMAGE_TOO_SMALL)
    assert small.count == 1 and small.evidence[0].asset_id == str(run.asset_ids[2])
    assert some.revision != none.revision
    monkeypatch.undo()

    world.measure(*run.asset_ids[:2])
    every = world.profiles.batch(run.batch_id, max_samples=1).pixels
    assert (every.status, every.unmeasured) == (EvidenceStatus.AVAILABLE, 0)
    assert all(len(one.evidence) == 1 for one in every.signals)
    assert any(one.count > 1 and one.truncated for one in every.signals)

    monkeypatch.setattr(image_measurement_service, "IMAGE_SIGNALS_VERSION", 999)
    stale = world.profiles.batch(run.batch_id).pixels
    assert (stale.status, stale.measured, stale.unmeasured) == (EvidenceStatus.MISSING, 0, 3)


def test_missing_media_is_not_called_unmeasured(world: World) -> None:
    run = world.ingest(world.folder("one", 2))
    assert run.batch_id is not None
    digest = run.assets[0].content_hash
    (world.root / "blobs" / digest[:2] / digest[2:4] / digest).unlink()
    pixels = world.profiles.batch(run.batch_id).pixels
    assert (pixels.total, pixels.unmeasured, pixels.missing_media) == (2, 1, 1)


def test_an_image_that_cannot_be_measured_is_not_counted_against_the_status(world: World) -> None:
    folder = world.folder("deep")
    Image.new("I;16", (64, 64), 30_000).save(folder / "deep.png")
    run = world.ingest(folder)
    assert run.batch_id is not None
    (deep,) = run.asset_ids
    world.measure(deep)

    def status() -> tuple[EvidenceStatus, int, int, int]:
        assert run.batch_id is not None
        pixels = world.profiles.batch(run.batch_id).pixels
        return pixels.status, pixels.total, pixels.measured, pixels.unsupported_bit_depth

    assert status() == (EvidenceStatus.NOT_APPLICABLE, 1, 0, 1)
    others = world.ingest(world.folder("one", 2), batch_id=run.batch_id)
    assert status() == (EvidenceStatus.MISSING, 3, 0, 1)
    first, second = others.asset_ids
    world.measure(first)
    assert status() == (EvidenceStatus.PARTIAL, 3, 1, 1)
    world.measure(second)
    assert status() == (EvidenceStatus.AVAILABLE, 3, 2, 1)


def test_vectors_are_told_only_for_the_model_named(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = world.ingest(world.folder("one", 4))
    assert run.batch_id is not None
    first, second, third, last = run.asset_ids
    assert world.profiles.batch(run.batch_id).diversity is None

    def told(model: EmbeddingModel = MODEL, **knobs: int) -> IngestBatchProfile:
        assert run.batch_id is not None
        return world.profiles.batch(run.batch_id, model=model, **knobs)

    none = told().diversity
    assert none is not None
    assert (none.status, none.missing, none.group_count) == (EvidenceStatus.MISSING, 4, None)
    assert none.reason is not None

    world.embed({first: NEAR, second: NEAR_TOO, third: APART})
    some = told().diversity
    assert some is not None and some.status is EvidenceStatus.PARTIAL
    assert (some.total, some.current, some.stale, some.missing) == (4, 3, 0, 1)
    assert (some.group_count, some.grouped_assets) == (1, 2)
    (group,) = some.groups
    assert group.size == 2 and set(group.asset_ids) == {first, second}
    sampled = told(max_samples=1).diversity
    assert sampled is not None
    assert (sampled.groups[0].size, len(sampled.groups[0].asset_ids)) == (2, 1)

    world.embed({last: APART})
    full = told().diversity
    assert full is not None
    assert (full.status, full.group_count) == (EvidenceStatus.AVAILABLE, 2)
    assert full.revision != some.revision

    unused = [
        told(MODEL.model_copy(update=one)) for one in ({"revision": REV2}, {"model_id": "other"})
    ]
    assert unused[0].revision != unused[1].revision
    other = unused[0].diversity
    assert other is not None
    assert (other.status, other.stale, other.missing) == (EvidenceStatus.MISSING, 4, 0)

    monkeypatch.setattr(_analytics_similarity, "ANALYTICS_MAX_COMPARED_VECTORS", 3)
    over = told().diversity
    assert over is not None
    assert (over.status, over.current) == (EvidenceStatus.UNAVAILABLE, 4)
    assert (over.group_count, over.groups) == (None, ()) and over.reason is not None


def test_a_batch_of_nothing_has_no_evidence_to_miss(world: World) -> None:
    batch = world.batches.create(world.project.id, "empty", [])
    told = world.profiles.batch(batch.id, model=MODEL)
    assert told.batch.assets == 0 and told.batch.dimensions.min_width is None
    assert told.pixels.status is EvidenceStatus.NOT_APPLICABLE
    assert told.diversity is not None
    assert told.diversity.status is EvidenceStatus.NOT_APPLICABLE


def test_the_revision_moves_with_the_batch_and_not_with_the_project_or_the_samples(
    world: World,
) -> None:
    run = world.ingest(world.folder("one", 3))
    assert run.batch_id is not None
    first = world.profiles.batch(run.batch_id)
    assert world.profiles.batch(run.batch_id) == first

    elsewhere = world.ingest(world.folder("two", 1, first_seed=40))
    again = world.profiles.batch(run.batch_id, max_samples=1)
    assert again.revision == first.revision and again.project.assets == 4

    world.batches.add_assets(run.batch_id, elsewhere.asset_ids)
    assert world.profiles.batch(run.batch_id).revision != first.revision

    alike = [world.batches.create(world.project.id, name, run.asset_ids) for name in "xy"]
    assert len({world.profiles.batch(one.id).revision for one in alike}) == 2


def test_the_revision_is_still_when_an_asset_the_batch_no_longer_holds_is_deleted(
    world: World,
) -> None:
    run = world.ingest(world.folder("one", 3))
    assert run.batch_id is not None
    first = world.profiles.batch(run.batch_id)
    gone = run.asset_ids[0]
    world.batches.remove_assets(run.batch_id, [gone])
    without = world.profiles.batch(run.batch_id)
    assert without.revision != first.revision

    with world.workspace.unit_of_work() as uow:
        uow.assets.delete(gone)

    assert world.profiles.attempt(run.job_id).items.assets_deleted_since == 1
    assert world.profiles.batch(run.batch_id) == without.model_copy(
        update={"project": without.project.model_copy(update={"assets": 2})}
    )


class Evident:
    """A batch in progress that has some of every evidence, and the ways to move one of it."""

    def __init__(self, world: World) -> None:
        self.world = world
        run = world.ingest(world.folder("one", 4))
        assert run.batch_id is not None
        self.batch_id, self.source_id = run.batch_id, run.source_id
        self.labeled, self.bare, self.third, self.last = run.asset_ids
        self.scan = Asset(
            project_id=world.project.id,
            modality="point_cloud",
            content_hash="0" * 64,
            uri="scan.pcd",
            point_cloud=SCAN,
        )
        with world.workspace.unit_of_work() as uow:
            uow.assets.add(self.scan)
        world.batches.add_assets(run.batch_id, [self.scan.id])
        self.job = world.open_job(run.batch_id)
        self.human = _box(self.labeled)
        self.shown = FrameOccurrence(
            source_id=self.source_id, position=0, timestamp=0.0, asset_id=self.bare
        )
        self.empty_run = IngestJob(
            source_id=self.source_id, state=IngestState.COMPLETED, batch_id=run.batch_id
        )
        with world.workspace.unit_of_work() as uow:
            uow.annotations.add(self.human)
            guess = {"provenance": "model", "model_ref": "m", "confidence": 0.4}
            uow.annotations.add(_box(self.labeled, job_id=self.job.id, **guess))
            uow.frame_occurrences.add(self.shown)
            uow.ingest_jobs.add(self.empty_run)
        world.embed({self.labeled: NEAR, self.bare: APART})

    def revision(self) -> str:
        return self.world.profiles.batch(self.batch_id, model=MODEL).revision

    def asset(self, asset_id: UUID, **facts: object) -> None:
        with self.world.workspace.unit_of_work() as uow:
            stored = uow.assets.get(asset_id)
            assert stored is not None
            uow.assets.update(stored.model_copy(update=facts))

    def label(self, **facts: object) -> None:
        with self.world.workspace.unit_of_work() as uow:
            uow.annotations.update(self.human.model_copy(update=facts))

    def relabel(self) -> None:
        with self.world.workspace.unit_of_work() as uow:
            uow.annotations.delete(self.human.id)
            uow.annotations.add(self.human.model_copy(update={"id": uuid4()}))

    def occurrence(self, **facts: object) -> None:
        with self.world.workspace.unit_of_work() as uow:
            uow.frame_occurrences.update(self.shown.model_copy(update=facts))

    def mark(self, asset_id: UUID, progress: AssetProgress) -> None:
        JobService(self.world.workspace).mark(self.job.id, asset_id, progress)

    def batch(self, **facts: object) -> None:
        with self.world.workspace.unit_of_work() as uow:
            stored = uow.batches.get(self.batch_id)
            assert stored is not None
            uow.batches.update(stored.model_copy(update=facts))

    def attempt(self) -> None:
        with self.world.workspace.unit_of_work() as uow:
            uow.ingest_jobs.add(self.empty_run.model_copy(update={"id": uuid4()}))

    def another_source(self) -> UUID:
        folder = self.world.folder("elsewhere")
        return SourceService(self.world.workspace).register_images(self.world.project.id, folder).id

    def lose_media(self) -> None:
        with self.world.workspace.unit_of_work() as uow:
            stored = uow.assets.get(self.bare)
        assert stored is not None
        digest = stored.content_hash
        (self.world.root / "blobs" / digest[:2] / digest[2:4] / digest).unlink()


MOVES: dict[str, Callable[[Evident, pytest.MonkeyPatch], object]] = {
    "profile version": lambda e, patch: patch.setattr(
        ingest_profile_service, "INGEST_BATCH_PROFILE_VERSION", 999
    ),
    "batch state": lambda e, _: e.batch(state=BatchState.COMPLETED),
    "scan content": lambda e, _: _write(
        e.world, "UPDATE asset SET content_hash = ? WHERE id = ?", "1" * 64, e.scan.id.hex
    ),
    "format": lambda e, _: e.asset(e.bare, format=ImageFormat.JPEG),
    "width": lambda e, _: e.asset(e.bare, width=999),
    "height": lambda e, _: e.asset(e.bare, height=999),
    "first source": lambda e, _: e.asset(e.bare, source_id=None),
    "frame timestamp": lambda e, _: e.asset(e.bare, frame_index=3, frame_timestamp=1.5),
    "capture group": lambda e, _: e.asset(e.bare, group_label="scene"),
    "preview": lambda e, _: e.asset(e.bare, thumbnail_hash=None),
    "arrival time": lambda e, _: e.asset(e.bare, ingested_at=None),
    "label content": lambda e, _: e.label(
        geometry=BboxGeometry(x=2, y=2, width=4, height=4),
    ),
    "label maker": lambda e, _: e.label(provenance="import"),
    "label identity": lambda e, _: e.relabel(),
    "label judged beside a judged one": lambda e, _: e.mark(e.labeled, AssetProgress.ANNOTATED),
    "reviewed empty": lambda e, _: e.mark(e.bare, AssetProgress.ANNOTATED),
    "skipped": lambda e, _: e.mark(e.bare, AssetProgress.SKIPPED),
    "occurrence position": lambda e, _: e.occurrence(position=7),
    "occurrence timestamp": lambda e, _: e.occurrence(timestamp=None),
    "occurrence asset": lambda e, _: e.occurrence(asset_id=e.third),
    "occurrence source": lambda e, _: e.occurrence(source_id=e.another_source()),
    "attempt": lambda e, _: e.attempt(),
    "attempt without a record": lambda e, _: _write(
        e.world, "UPDATE ingest_job SET processed = 1 WHERE id = ?", e.empty_run.id.hex
    ),
    "read outcome": lambda e, _: _write(
        e.world, "UPDATE ingest_input SET outcome = 'reused' WHERE asset_id = ?", e.bare.hex
    ),
    "read asset": lambda e, _: _write(
        e.world,
        "UPDATE ingest_input SET asset_id = ? WHERE asset_id = ?",
        e.scan.id.hex,
        e.bare.hex,
    ),
    "read source": lambda e, _: _write(
        e.world, "UPDATE ingest_job SET source_id = ?", e.another_source().hex
    ),
    "pixel measurement": lambda e, _: e.world.measure(e.bare),
    "missing media": lambda e, _: e.lose_media(),
    "current vectors": lambda e, _: e.world.embed({e.third: APART}),
    "stale vectors": lambda e, _: e.world.embed(
        {e.third: APART}, MODEL.model_copy(update={"revision": REV2})
    ),
    "vector status": lambda e, patch: patch.setattr(
        _analytics_similarity, "ANALYTICS_MAX_COMPARED_VECTORS", 1
    ),
}


@pytest.mark.parametrize("moved", MOVES)
def test_the_revision_moves_with_each_thing_the_profile_reads(
    world: World, monkeypatch: pytest.MonkeyPatch, moved: str
) -> None:
    evident = Evident(world)
    before = evident.revision()
    assert evident.revision() == before

    MOVES[moved](evident, monkeypatch)

    assert evident.revision() != before


def _state(world: World) -> tuple[object, ...]:
    derived = {
        path.relative_to(world.root).as_posix(): path.read_bytes()
        for path in sorted(world.root.rglob("*"))
        if path.is_file() and not path.name.startswith("visionset.db")
    }
    return dump(world.root), blob_hashes(world.root), derived


def test_reading_writes_nothing_and_queues_nothing(world: World) -> None:
    run = world.ingest(world.folder("one", 3))
    video = world.clip(0, 1)
    assert run.batch_id is not None
    world.embed({one: NEAR for one in run.asset_ids})
    world.measure(run.asset_ids[0])
    before = _state(world)

    for attempt_id in (run.job_id, video):
        world.profiles.attempt(attempt_id)
        world.profiles.inputs(attempt_id)
    world.profiles.batch(run.batch_id, model=MODEL)

    assert _state(world) == before
    assert world.workspace.job_queue.list() == []


def test_a_larger_batch_costs_no_more_statements(world: World) -> None:
    """Below one block of a bulk read: however many assets, labels, positions, vectors and jobs."""
    SchemaService(world.workspace).create_version(
        world.project.id, [LabelClass(name="car", geometries=(GeometryType.BBOX,))]
    )

    def filled(name: str, count: int, seed: int) -> UUID:
        run = world.ingest(world.folder(name, count, first_seed=seed), batch_name=name)
        assert run.batch_id is not None
        world.embed(dict.fromkeys(run.asset_ids, NEAR))
        world.batches.approve(run.batch_id, BySize(size=1))
        jobs = world.batches.jobs(run.batch_id)
        assert len(jobs) == count
        with world.workspace.unit_of_work() as uow:
            source_id = run.source_id
            for position, asset_id in enumerate(run.asset_ids):
                uow.annotations.add(_box(asset_id, job_id=jobs[position].id))
                uow.frame_occurrences.add(
                    FrameOccurrence(
                        source_id=source_id, position=position, timestamp=None, asset_id=asset_id
                    )
                )
        return run.batch_id

    counts = []
    for batch_id in (filled("small", 2, 0), filled("large", 20, 100)):
        with executed_statements() as statements:
            told = world.profiles.batch(batch_id, model=MODEL)
        assert told.labels.unreviewed == told.batch.assets == told.batch.occurrences
        counts.append(len(statements))
    assert counts[0] == counts[1]


def test_recording_costs_the_same_statements_for_two_items_as_for_twenty(world: World) -> None:
    counts = []
    for name, count, seed in (("small", 2, 0), ("large", 20, 100)):
        folder = world.folder(name, count, first_seed=seed)
        with executed_statements() as statements:
            world.ingest(folder)
        counts.append(sum("ingest_input" in one for one in statements))
    assert counts == [2, 2], "one delete and one bulk insert"


# --- storage --------------------------------------------------------------------------------


def test_a_backup_and_its_restore_keep_the_record(world: World, tmp_path: Path) -> None:
    run = world.ingest(world.folder("one", 2))
    told, listed = world.profiles.attempt(run.job_id), world.profiles.inputs(run.job_id)
    backups = BackupService(SqliteDatabaseArchive())
    backups.backup(world.root, tmp_path / "backup")
    backups.restore(tmp_path / "backup", tmp_path / "restored")
    with WorkspaceService.open(tmp_path / "restored") as restored:
        profiles = IngestProfileService(restored)
        assert profiles.attempt(run.job_id) == told
        assert profiles.inputs(run.job_id) == listed


def test_a_file_before_the_revision_gains_an_empty_table_that_keeps_its_rules(
    tmp_path: Path,
) -> None:
    fresh, old = tmp_path / "fresh.db", tmp_path / "old.db"
    _upgraded(fresh, packaged_chain())
    _upgraded(old, _before(tmp_path, "b4f7d92c60ae"))
    connection = sqlite3.connect(old)
    ids = [uuid4().hex for _ in range(4)]
    workspace, project, source, job = ids
    now = "2026-01-01T00:00:00+00:00"
    with connection:
        connection.execute("INSERT INTO workspace (id, name) VALUES (?, 'ws')", (workspace,))
        connection.execute(
            "INSERT INTO project (id, workspace_id, name, created_at) VALUES (?, ?, 'p', ?)",
            (project, workspace, now),
        )
        connection.execute(
            "INSERT INTO source (id, project_id, kind, path, registered_at, capture_params)"
            " VALUES (?, ?, 'image_directory', '/in', ?, '{}')",
            (source, project, now),
        )
        connection.execute(
            "INSERT INTO ingest_job (id, source_id, state) VALUES (?, ?, 'completed')",
            (job, source),
        )
    connection.close()

    _upgraded(old, packaged_chain())

    assert _schema(old) == _schema(fresh)
    connection = sqlite3.connect(old)
    connection.execute("PRAGMA foreign_keys = ON")
    insert = "INSERT INTO ingest_input VALUES (?, ?, ?, ?, 'a.png', 'new', NULL)"
    assert connection.execute("SELECT count(*) FROM ingest_input").fetchone() == (0,)
    assert connection.execute("SELECT id FROM ingest_job").fetchall() == [(job,)]
    with connection:
        connection.execute(insert, (uuid4().hex, job, None, 0))
    for owner, refusal in ((None, "CHECK"), (job, "UNIQUE")):
        with pytest.raises(sqlite3.IntegrityError, match=refusal), connection:
            connection.execute(insert, (uuid4().hex, owner, None, 0))
    with connection:
        connection.execute("DELETE FROM source")
    assert connection.execute("SELECT count(*) FROM ingest_input").fetchone() == (0,)
    connection.close()
