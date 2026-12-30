"""`IngestService`: content identity, recorded origin, and the per-file report.

**There is no video here at all**, and that is the service's shape rather than an
omission in its tests: `IngestService` reads a directory of files this process can
open. A clip's frames arrive through `VideoImportService`, decoded by a browser or
by `VideoIngestService`, which have their own files. The multi-frame assertions
that remain are about animated GIFs, which really are decomposed here.

Assertions are about the contract rather than the implementation: "one blob" is
counted on disk because that is the acceptance criterion in the issue, and "the
same asset" compares ids rather than row counts.
"""

import hashlib
import os
import sys
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import BinaryIO
from uuid import UUID, uuid4

import pytest
from PIL import Image
from pydantic import ValidationError
from tests.fixtures.media import (
    TRUNCATIONS,
    write_corrupt_image,
    write_empty_file,
    write_exif_rotated_image,
    write_image,
    write_images,
    write_jpeg_with_a_mistyped_exif_tag,
    write_png_with_a_short_ihdr,
    write_ppm_with_a_bad_header,
    write_truncated_image,
    write_unsupported_file,
)

from visionset.kernel import (
    AssetNotFound,
    BatchNotEditable,
    BatchNotFound,
    IngestJobNotFound,
    InvalidName,
    InvalidTransition,
    ProjectNotFound,
    SourceNotFound,
    ThumbnailNotCached,
    UnsupportedMedia,
    WorkspaceCorrupt,
)
from visionset.kernel.adapters import PillowImageProcessor
from visionset.kernel.domain import (
    INGEST_TRANSITIONS,
    Asset,
    BatchState,
    DecodedStill,
    GeometryType,
    ImageFormat,
    ImageMetadata,
    IngestCompleted,
    IngestFailureKind,
    IngestJob,
    IngestState,
    LabelClass,
)
from visionset.kernel.ports import (
    DEFAULT_THUMBNAIL_MAX_EDGE,
    THUMBNAIL_FORMAT,
)
from visionset.kernel.services import (
    BatchService,
    IngestService,
    ProjectService,
    SchemaService,
    SourceService,
    WorkspaceService,
)

# Private, and imported deliberately: the sort key is module level precisely so
# each of its four terms can be shown to be load-bearing against constructed
# assets, which a real ingest cannot arrange.
from visionset.kernel.services.ingest_service import _in_stable_order


class _WatchingProcessor:
    """The real decoder, plus a look at the run's own row before each file.

    Injected through the composition point. The look is taken
    through a **second** `WorkspaceService` opened on the same directory,
    because what is being tested is that the counters are committed while the
    run is still going — a read on the service doing the work would prove less.
    """

    def __init__(self, root: Path, source_id: list[UUID], seen: list[IngestJob]) -> None:
        self._root = root
        self._source_id = source_id  # filled by the test once the source exists
        self._seen = seen
        self._real = PillowImageProcessor()

    def _observe(self) -> None:
        watcher = WorkspaceService.open(self._root)
        try:
            self._seen.append(IngestService(watcher).list(self._source_id[0])[-1])
        finally:
            watcher.close()

    def probe(self, content: BinaryIO, *, name: str | None = None) -> ImageMetadata:
        self._observe()
        return self._real.probe(content, name=name)

    def stills(self, content: BinaryIO, *, name: str | None = None) -> Iterator[DecodedStill]:
        self._observe()
        return self._real.stills(content, name=name)

    def thumbnail(
        self, content: BinaryIO, *, max_edge: int = 256, name: str | None = None
    ) -> bytes:
        return self._real.thumbnail(content, max_edge=max_edge, name=name)


class _FailsOnNthFile:
    """A decoder that stops being a decoder partway through, and not politely.

    `OSError` rather than a `MediaError`: the point is a cause the run cannot
    report per file and has to fail on, which is what leaves the counters
    holding the position it reached.
    """

    def __init__(self, nth: int) -> None:
        self._nth = nth
        self._calls = 0
        self._real = PillowImageProcessor()

    def probe(self, content: BinaryIO, *, name: str | None = None) -> ImageMetadata:
        return self._real.probe(content, name=name)

    def stills(self, content: BinaryIO, *, name: str | None = None) -> Iterator[DecodedStill]:
        self._calls += 1
        if self._calls == self._nth:
            raise OSError("the disk went away")
        return self._real.stills(content, name=name)

    def thumbnail(
        self, content: BinaryIO, *, max_edge: int = 256, name: str | None = None
    ) -> bytes:
        return self._real.thumbnail(content, max_edge=max_edge, name=name)


class _ThumbnaillessProcessor:
    """A decoder that reads every file and renders a preview for none of them.

    The refusal is a `MediaError`, which is the case that matters: a preview is
    a cache, so it must degrade to a NULL rather than travel out as an
    `IngestFailure` about a file that is perfectly good.
    """

    def __init__(self) -> None:
        self._real = PillowImageProcessor()

    def probe(self, content: BinaryIO, *, name: str | None = None) -> ImageMetadata:
        return self._real.probe(content, name=name)

    def stills(self, content: BinaryIO, *, name: str | None = None) -> Iterator[DecodedStill]:
        return self._real.stills(content, name=name)

    def thumbnail(
        self, content: BinaryIO, *, max_edge: int = 256, name: str | None = None
    ) -> bytes:
        raise UnsupportedMedia("no preview today")


class Fixture:
    """A workspace with one project, a directory to fill, and every service."""

    def __init__(self, tmp_path: Path, name: str = "ws") -> None:
        self.tmp_path = tmp_path
        self.root = tmp_path / name
        self.workspace = WorkspaceService.init(self.root)
        self.projects = ProjectService(self.workspace)
        self.sources = SourceService(self.workspace)
        self.batches = BatchService(self.workspace)
        self.ingest = IngestService(self.workspace)
        self.project = self.projects.create(f"{name}-project")
        self.stills = tmp_path / f"{name}-stills"
        self.stills.mkdir()

    def blob_hashes(self) -> set[str]:
        """Every blob on disk, named by its hash — `put` is content-addressed."""
        return {path.name for path in (self.root / "blobs").rglob("*") if path.is_file()}

    def blob_count(self) -> int:
        """Blobs on disk, **cached previews included**: distinct bytes of any kind."""
        return len(self.blob_hashes())

    def content_blob_count(self) -> int:
        """The same, with the previews subtracted — ingested content only.

        Every deduplication claim in this file is about *content*: the same
        image is stored once. A preview is stored beside each asset,
        so a bare `blob_count` would make "one image, one blob" read as two and
        say nothing about the dedup it is there to prove. Every project in the
        workspace is walked, because two of these tests ingest into two.
        """
        previews: set[str] = set()
        with self.workspace.unit_of_work() as uow:
            for project in uow.projects.list(self.workspace.workspace_id):
                previews |= {
                    asset.thumbnail_hash
                    for asset in uow.assets.list(project.id)
                    if asset.thumbnail_hash is not None
                }
        return len(self.blob_hashes() - previews)

    def assets(self) -> list[Asset]:
        with self.workspace.unit_of_work() as uow:
            return uow.assets.list(self.project.id)

    def freeze(self, batch_id: UUID) -> None:
        """Approve the batch, creating the schema version approval has to pin."""
        SchemaService(self.workspace).create_version(
            self.project.id, [LabelClass(name="thing", geometries=(GeometryType.BBOX,))]
        )
        self.batches.approve(batch_id)

    def job_in(self, state: IngestState) -> IngestJob:
        """A job in `state`, over a source of two images that is readable now.

        Three of the four are walked to through real operations — `pending` is
        what `enqueue` leaves, `completed` is a run that works, and `failed` is a
        run whose directory was taken away and put back. Only `running` is
        written directly, and it is the one state no operation leaves behind: a
        run that reaches it either finishes or fails inside the same call, and a
        row stuck there is by definition a process that died. Leaving it out
        would leave a quarter of the table unswept.
        """
        write_images(self.stills, count=2)
        source = self.sources.register_images(self.project.id, self.stills)
        if state is IngestState.PENDING:
            return self.ingest.enqueue(source.id)
        if state is IngestState.COMPLETED:
            return self.ingest.get(self.ingest.ingest(source.id).job_id)
        if state is IngestState.FAILED:
            files = sorted(self.stills.iterdir())
            for path in files:
                path.unlink()
            self.stills.rmdir()
            with pytest.raises(FileNotFoundError):
                self.ingest.ingest(source.id)
            self.stills.mkdir()
            write_images(self.stills, count=2)
            return self.ingest.list(source.id)[0]
        with self.workspace.unit_of_work() as uow:
            return uow.ingest_jobs.add(
                IngestJob(source_id=source.id, state=state, batch_name="planted")
            )

    def close(self) -> None:
        self.workspace.close()


# --- a directory of stills ------------------------------------------------


def test_a_directory_of_stills_becomes_assets_in_a_draft_batch(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    paths = write_images(fixture.stills, count=3)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    assert (result.created, result.deduplicated, result.failed) == (3, 0, 0)
    batch = fixture.batches.get(result.batch_id)
    assert batch.state is BatchState.DRAFT
    assert batch.name == fixture.stills.name
    assert batch.asset_ids == list(result.asset_ids)
    # Filename order, so a re-run of an unchanged directory lines up with the first.
    assert [asset.uri for asset in result.assets] == [str(path) for path in sorted(paths)]
    for asset in result.assets:
        assert asset.source_id == source.id
        assert (asset.frame_index, asset.frame_timestamp) == (None, None)
        assert fixture.workspace.blob_store.exists(asset.thumbnail_hash or "")
    # Three images and the three previews beside them, none of them shared.
    assert (fixture.blob_count(), fixture.content_blob_count()) == (6, 3)

    job = fixture.ingest.get(result.job_id)
    assert (job.state, job.error) == (IngestState.COMPLETED, None)
    assert (job.source_id, job.batch_id) == (source.id, result.batch_id)
    assert (job.processed, job.total) == (3, 3)
    with fixture.workspace.unit_of_work() as uow:
        assert fixture.ingest.require_job(uow, result.job_id).id == result.job_id
    fixture.close()


def test_every_asset_records_what_the_decoder_reported_and_a_jpeg_preview(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    write_image(fixture.stills / "a.png", size=(40, 30), seed=1)
    write_image(fixture.stills / "b.jpg", size=(40, 30), seed=2)
    write_image(fixture.stills / "truth.jpg", seed=3).rename(fixture.stills / "liar.png")
    write_image(fixture.stills / "upright.jpg", size=(32, 24), orientation=6)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    by_name = {Path(asset.uri).name: asset for asset in result.assets}
    assert {name: asset.format for name, asset in by_name.items()} == {
        "a.png": ImageFormat.PNG,
        "b.jpg": ImageFormat.JPEG,
        "liar.png": ImageFormat.JPEG,
        "upright.jpg": ImageFormat.JPEG,
    }
    assert (by_name["a.png"].width, by_name["a.png"].height) == (40, 30)
    # Orientation is applied rather than reported; this is where it lands.
    assert (by_name["upright.jpg"].width, by_name["upright.jpg"].height) == (24, 32)
    assert {_preview(fixture, asset).format for asset in result.assets} == {THUMBNAIL_FORMAT}
    fixture.close()


def test_an_entry_that_is_not_a_regular_file_is_reported_as_skipped(tmp_path: Path) -> None:
    """Top level only — recursion is a question about what the source *is*."""
    fixture = Fixture(tmp_path)
    write_image(fixture.stills / "real.png", seed=5)
    write_images(fixture.stills / "nested", count=3)
    (fixture.stills / "alias.png").symlink_to(fixture.stills / "real.png")
    (fixture.stills / "dangling.png").symlink_to(tmp_path / "gone.png")
    (fixture.stills / "loop").symlink_to(fixture.stills / "loop")
    os.mkfifo(fixture.stills / "pipe")
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    assert result.created == 1
    skipped = {failure.name: failure for failure in result.failures}
    assert skipped.keys() == {"nested", "dangling.png", "loop", "pipe"}
    assert {failure.kind for failure in result.failures} == {IngestFailureKind.SKIPPED}
    assert skipped["loop"].reason == "a symbolic link that loops back on itself"
    assert fixture.ingest.get(result.job_id).total == 6
    fixture.close()


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-000 file anyway")
def test_a_file_the_system_will_not_open_is_reported_and_the_run_carries_on(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    write_image(fixture.stills / "a.png", seed=1)
    write_image(fixture.stills / "b.png", seed=2)
    (fixture.stills / "a.png").chmod(0)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    try:
        result = fixture.ingest.ingest(source.id)
    finally:
        (fixture.stills / "a.png").chmod(0o644)

    assert result.created == 1
    assert [(f.name, f.kind) for f in result.failures] == [("a.png", IngestFailureKind.UNREADABLE)]
    assert str(tmp_path) not in result.failures[0].reason
    assert fixture.ingest.get(result.job_id).state is IngestState.COMPLETED
    fixture.close()


def test_a_symbolic_link_out_of_the_directory_is_skipped_and_never_read(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=1)
    outside = tmp_path / "outside"
    outside.mkdir()
    write_image(outside / "secret.png", seed=99)
    (fixture.stills / "escape.png").symlink_to(outside / "secret.png")
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    assert result.created == 1
    assert [(f.name, f.kind) for f in result.failures] == [
        ("escape.png", IngestFailureKind.SKIPPED)
    ]
    assert str(tmp_path) not in result.failures[0].reason
    fixture.close()


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any directory")
@pytest.mark.parametrize("mode", [0, 0o444], ids=["unlistable", "unsearchable"])
def test_an_unreadable_directory_fails_the_run_without_naming_its_path(
    tmp_path: Path, mode: int
) -> None:
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=1)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    fixture.stills.chmod(mode)
    try:
        with pytest.raises(PermissionError):
            fixture.ingest.ingest(source.id)
    finally:
        fixture.stills.chmod(0o755)

    job = fixture.ingest.list(source.id)[0]
    assert job.state is IngestState.FAILED
    assert job.error is not None
    assert "Permission denied" in job.error
    assert str(tmp_path) not in job.error
    fixture.close()


def test_a_missing_directory_fails_the_run_without_naming_its_path(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    seen: list[IngestCompleted] = []
    fixture.workspace.event_bus.subscribe(IngestCompleted, seen.append)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    fixture.stills.rmdir()

    with pytest.raises(FileNotFoundError):
        fixture.ingest.ingest(source.id)

    job = fixture.ingest.list(source.id)[0]
    assert job.state is IngestState.FAILED
    assert job.error is not None
    assert str(tmp_path) not in job.error
    assert seen == []
    fixture.close()


def test_a_video_in_the_directory_is_told_where_clips_go(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    write_unsupported_file(fixture.stills / "drive.mp4")
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    assert result.failures[0].kind is IngestFailureKind.UNSUPPORTED
    reason = result.failures[0].reason
    assert "Ingest the clip by itself as a video" in reason
    assert "system video decoder" in reason
    assert "browser" in reason
    fixture.close()


def test_an_empty_directory_creates_no_batch(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id, batch_name="named")

    assert result.assets == ()
    assert result.batch_id is None
    assert fixture.batches.list(fixture.project.id) == []
    job = fixture.ingest.get(result.job_id)
    assert job.state is IngestState.COMPLETED
    assert job.batch_id is None
    assert (job.processed, job.total) == (0, 0)
    fixture.close()


# --- identity is the content hash -----------------------------------------


def test_the_same_image_in_two_sources_is_one_blob_and_one_asset(tmp_path: Path) -> None:
    """Origin and arrival are provenance, not identity: a second sighting rewrites neither."""
    fixture = Fixture(tmp_path)
    other = tmp_path / "second"
    write_image(fixture.stills / "shared.png", seed=7)
    write_image(other / "shared.png", seed=7)
    first = fixture.sources.register_images(fixture.project.id, fixture.stills)
    second = fixture.sources.register_images(fixture.project.id, other)

    original = fixture.ingest.ingest(first.id)
    again = fixture.ingest.ingest(second.id, batch_name="second")

    assert fixture.content_blob_count() == 1
    assert len(fixture.assets()) == 1
    assert (again.created, again.deduplicated) == (0, 1)
    assert again.asset_ids == original.asset_ids
    (asset,) = again.assets
    assert asset.source_id == first.id
    assert asset.uri == str(fixture.stills / "shared.png")
    assert asset.ingested_at == original.assets[0].ingested_at
    # Not new data, but part of what this run was asked to gather.
    assert again.batch_id is not None
    assert fixture.batches.get(again.batch_id).asset_ids == list(original.asset_ids)
    fixture.close()


def test_two_identical_files_in_one_directory_become_one_asset(tmp_path: Path) -> None:
    """Within-run dedup. Without it the pair reaches the unique index and the run dies."""
    fixture = Fixture(tmp_path)
    write_image(fixture.stills / "a.png", seed=3)
    write_image(fixture.stills / "b.png", seed=3)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    assert result.created == 1
    assert result.deduplicated == 1
    assert len(result.assets) == 1
    assert (fixture.content_blob_count(), fixture.blob_count()) == (1, 2)
    fixture.close()


def test_re_ingesting_one_source_creates_nothing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=3)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    first = fixture.ingest.ingest(source.id)

    again = fixture.ingest.ingest(source.id)

    assert (again.created, again.deduplicated) == (0, 3)
    assert again.assets == first.assets
    assert fixture.content_blob_count() == 3
    assert again.batch_id is None
    assert [b.id for b in fixture.batches.list(fixture.project.id)] == [first.batch_id]
    assert fixture.ingest.get(again.job_id).batch_name is None

    # Naming the batch is asking for one, whatever is already known.
    named = fixture.ingest.ingest(source.id, batch_name="second-pass")

    batch = fixture.batches.get(named.batch_id)
    assert (batch.name, batch.asset_ids) == ("second-pass", list(first.asset_ids))
    runs = [first.job_id, again.job_id, named.job_id]
    assert [job.id for job in fixture.ingest.list(source.id)] == runs
    fixture.close()


def test_a_directory_ingested_again_after_its_batch_was_deleted_starts_over(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=3)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    first = fixture.ingest.ingest(source.id)
    fixture.batches.delete(first.batch_id, confirm=True)
    assert fixture.assets() == []

    again = fixture.ingest.ingest(
        fixture.sources.register_images(fixture.project.id, fixture.stills).id
    )

    assert (again.created, again.deduplicated) == (3, 0)
    assert not set(again.asset_ids) & set(first.asset_ids)
    assert fixture.batches.get(again.batch_id).asset_ids == list(again.asset_ids)
    assert fixture.content_blob_count() == 3
    assert fixture.ingest.get(first.job_id).batch_id is None
    fixture.close()


def test_an_ingest_whose_matched_assets_are_deleted_before_it_batches_them_stores_them_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=2)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    first = fixture.ingest.ingest(source.id)
    write_images(fixture.stills, count=5)
    materialize = IngestService._materialize

    def deleted_meanwhile(self: IngestService, *args: object) -> object:
        monkeypatch.setattr(IngestService, "_materialize", materialize)
        fixture.batches.delete(first.batch_id, confirm=True)
        return materialize(self, *args)  # type: ignore[arg-type]

    monkeypatch.setattr(IngestService, "_materialize", deleted_meanwhile)
    again = fixture.ingest.ingest(source.id, batch_name="again")

    assert (again.created, again.deduplicated) == (5, 0)
    assert again.created_asset_ids == again.asset_ids
    assert not set(again.asset_ids) & set(first.asset_ids)
    assert fixture.batches.get(again.batch_id).asset_ids == list(again.asset_ids)
    fixture.close()


def _interrupted_before_batching(fixture: Fixture, monkeypatch: pytest.MonkeyPatch) -> UUID:
    """Store the assets, then die before they reach a batch. Returns the source id."""
    write_images(fixture.stills, count=2)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    def dies(*_: object) -> None:
        raise RuntimeError("interrupted")

    with monkeypatch.context() as patched:
        patched.setattr(fixture.ingest, "_materialize", dies)
        with pytest.raises(RuntimeError):
            fixture.ingest.ingest(source.id)
    assert len(fixture.assets()) == 2
    assert fixture.batches.list(fixture.project.id) == []
    return source.id


def test_re_running_an_ingest_interrupted_before_batching_heals_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = Fixture(tmp_path)
    source_id = _interrupted_before_batching(fixture, monkeypatch)

    again = fixture.ingest.ingest(source_id)

    assert again.created == 0
    assert again.batch_id is not None
    assert len(fixture.batches.get(again.batch_id).asset_ids) == 2
    fixture.close()


def test_resuming_an_ingest_interrupted_before_batching_heals_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = Fixture(tmp_path)
    source_id = _interrupted_before_batching(fixture, monkeypatch)
    failed = fixture.ingest.list(source_id)[0]

    resumed = fixture.ingest.resume(failed.id)

    assert resumed.batch_id is not None
    assert len(fixture.batches.get(resumed.batch_id).asset_ids) == 2
    fixture.close()


def test_two_projects_ingesting_one_image_are_two_assets_over_one_blob(tmp_path: Path) -> None:
    """The unique index is per project — that is what makes `project_id` the parent."""
    fixture = Fixture(tmp_path)
    write_image(fixture.stills / "shared.png", seed=7)
    other = fixture.projects.create("second-project")
    here = fixture.sources.register_images(fixture.project.id, fixture.stills)
    there = fixture.sources.register_images(other.id, fixture.stills)

    mine = fixture.ingest.ingest(here.id)
    theirs = fixture.ingest.ingest(there.id)

    assert mine.asset_ids != theirs.asset_ids
    assert mine.assets[0].content_hash == theirs.assets[0].content_hash
    # Repeatability, never against a hardcoded hash: Pillow promises it only within one build.
    assert mine.assets[0].thumbnail_hash == theirs.assets[0].thumbnail_hash
    assert (fixture.content_blob_count(), fixture.blob_count()) == (1, 2)
    fixture.close()


# --- the backstops under it -----------------------------------------------


def test_the_store_refuses_a_second_asset_or_source_with_the_same_identity(
    tmp_path: Path,
) -> None:
    """The rule is the service's; the index is what makes it more than a wish."""
    from visionset.kernel import ConstraintViolated

    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=1)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    ingested = fixture.ingest.ingest(source.id).assets[0]

    with pytest.raises(ConstraintViolated), fixture.workspace.unit_of_work() as uow:
        uow.assets.add(ingested.model_copy(update={"id": uuid4()}))
    with pytest.raises(ConstraintViolated), fixture.workspace.unit_of_work() as uow:
        uow.sources.add(source.model_copy(update={"id": uuid4()}))
    fixture.close()


# --- the target batch -----------------------------------------------------


def test_a_source_name_stored_before_the_rules_still_names_a_batch(tmp_path: Path) -> None:
    """The default is derived, so it is made storable rather than refused (#969)."""
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=1)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    with fixture.workspace.unit_of_work() as uow:
        uow.sources.update(source.model_copy(update={"display_name": "dash\tcam" + "x" * 300}))

    result = fixture.ingest.ingest(source.id)

    assert fixture.batches.get(result.batch_id).name == ("dash cam" + "x" * 300)[:255]
    with pytest.raises(InvalidName):
        fixture.ingest.ingest(source.id, batch_name="dash\tcam")
    fixture.close()


def test_an_existing_draft_batch_is_added_to_rather_than_replaced(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=2)
    first = fixture.sources.register_images(fixture.project.id, fixture.stills)
    original = fixture.ingest.ingest(first.id)
    more = tmp_path / "more"
    write_images(more, count=2, first_seed=50)
    second = fixture.sources.register_images(fixture.project.id, more)

    again = fixture.ingest.ingest(second.id, batch_id=original.batch_id)

    assert again.batch_id == original.batch_id
    batch = fixture.batches.get(original.batch_id)
    assert batch.asset_ids == [*original.asset_ids, *again.asset_ids]
    fixture.close()


def test_ingesting_into_a_frozen_batch_is_refused_before_anything_is_decoded(
    tmp_path: Path,
) -> None:
    """Fail-fast asserted rather than assumed: no blobs, no assets, no job left running."""
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=2)
    seed = fixture.sources.register_images(fixture.project.id, fixture.stills)
    opened = fixture.ingest.ingest(seed.id)
    fixture.freeze(opened.batch_id)
    more = tmp_path / "more"
    write_images(more, count=2, first_seed=90)
    second = fixture.sources.register_images(fixture.project.id, more)
    blobs_before = fixture.blob_count()

    with pytest.raises(BatchNotEditable):
        fixture.ingest.ingest(second.id, batch_id=opened.batch_id)
    with pytest.raises(BatchNotEditable):
        fixture.ingest.enqueue(second.id, batch_id=opened.batch_id)

    assert fixture.blob_count() == blobs_before
    assert len(fixture.assets()) == 2
    assert fixture.ingest.list(second.id) == []
    fixture.close()


def test_what_another_workspace_holds_reads_as_missing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    elsewhere = Fixture(tmp_path, name="other")
    stranger = elsewhere.batches.create(elsewhere.project.id, "theirs")
    their_source = elsewhere.sources.register_images(elsewhere.project.id, elsewhere.stills)
    theirs = elsewhere.ingest.ingest(their_source.id)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    with pytest.raises(BatchNotFound):
        fixture.ingest.ingest(source.id, batch_id=stranger.id)
    with pytest.raises(IngestJobNotFound):
        fixture.ingest.get(theirs.job_id)
    with pytest.raises(ProjectNotFound):
        fixture.ingest.backfill_thumbnails(elsewhere.project.id)

    elsewhere.close()
    fixture.close()


def test_a_batch_of_another_project_reads_as_missing_even_when_it_is_frozen(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=2)
    other = fixture.projects.create("elsewhere")
    draft = fixture.batches.create(other.id, "theirs")
    theirs = fixture.root / "theirs"
    write_images(theirs, count=1, first_seed=50)
    frozen = fixture.ingest.ingest(fixture.sources.register_images(other.id, theirs).id)
    SchemaService(fixture.workspace).create_version(
        other.id, [LabelClass(name="thing", geometries=(GeometryType.BBOX,))]
    )
    fixture.batches.approve(frozen.batch_id)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    blobs_before = fixture.blob_count()

    for batch_id in (draft.id, frozen.batch_id):
        with pytest.raises(BatchNotFound):
            fixture.ingest.ingest(source.id, batch_id=batch_id)

    assert fixture.blob_count() == blobs_before
    assert fixture.ingest.list(source.id) == []
    fixture.close()


# --- the per-file report --------------------------------------------------


# --- the job record -------------------------------------------------------


# --- the transition table, swept in full ----------------------------------


@pytest.mark.parametrize("origin", list(IngestState), ids=lambda s: f"from-{s.value}")
def test_the_transition_table_is_the_whole_of_what_can_be_resumed(
    tmp_path: Path, origin: IngestState
) -> None:
    """Every state, checked against the table itself rather than against a list.

    `resume` is the one operation that names a target — `running` — so the
    column of the square it can reach is the whole of what there is to sweep.
    `resumable` is the same pre-check, spelled for a caller that runs the work elsewhere.
    """
    fixture = Fixture(tmp_path)
    job = fixture.job_in(origin)

    if IngestState.RUNNING in INGEST_TRANSITIONS[origin]:
        assert fixture.ingest.resumable(job.id).id == job.id
        assert fixture.ingest.get(job.id).state is origin
        assert fixture.ingest.resume(job.id).job_id == job.id
        assert fixture.ingest.get(job.id).state is IngestState.COMPLETED
    else:
        final = "it is final and cannot change" if not INGEST_TRANSITIONS[origin] else ""
        for refused in (fixture.ingest.resumable, fixture.ingest.resume):
            with pytest.raises(InvalidTransition, match=f"cannot become.*{final}"):
                refused(job.id)
        assert fixture.ingest.get(job.id).state is origin
    fixture.close()


def test_a_completed_run_can_go_nowhere_and_a_stuck_one_cannot_be_resumed() -> None:
    """A crashed process is not a reported failure, and must not be overwritten.

    Ingesting the source again is the remedy — content addressing makes that
    create nothing — and it leaves the stuck row as the record of the crash.
    """
    assert INGEST_TRANSITIONS[IngestState.COMPLETED] == frozenset()
    assert IngestState.RUNNING not in INGEST_TRANSITIONS[IngestState.RUNNING]


# --- progress, while the run is still going -------------------------------


def test_progress_is_visible_to_somebody_who_is_not_running_the_ingest(
    tmp_path: Path,
) -> None:
    """The polling contract, read the way the API and the UI will read it.

    The observer is a *second* `WorkspaceService` opened on the same directory,
    not another call on the one doing the work: what is being claimed is that
    the counters are committed as the run goes, and only a separate connection
    can show that.
    """
    root = tmp_path / "ws"
    source_id: list[UUID] = []
    seen: list[IngestJob] = []
    workspace = WorkspaceService.init(
        root, image_processor_factory=lambda: _WatchingProcessor(root, source_id, seen)
    )
    projects = ProjectService(workspace)
    sources = SourceService(workspace)
    ingest = IngestService(workspace)
    project = projects.create("p")
    stills = tmp_path / "stills"
    stills.mkdir()
    write_images(stills, count=3)
    source = sources.register_images(project.id, stills)
    source_id.append(source.id)

    result = ingest.ingest(source.id)

    # One observation per file, each taken before that file was counted.
    assert [job.processed for job in seen] == [0, 1, 2]
    assert {job.total for job in seen} == {3}
    assert {job.state for job in seen} == {IngestState.RUNNING}
    assert ingest.get(result.job_id).processed == 3
    workspace.close()


# --- the report, on the row -----------------------------------------------


# --- asking for a run without doing it -------------------------------------


def test_enqueue_leaves_a_pending_job_that_resume_starts(tmp_path: Path) -> None:
    """The half a caller needs when the work happens somewhere else."""
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=2)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    job = fixture.ingest.enqueue(source.id, batch_name="monday")

    assert job.state is IngestState.PENDING
    assert (job.processed, job.total, job.failures) == (0, None, ())
    assert fixture.assets() == []
    assert fixture.batches.list(fixture.project.id) == []

    result = fixture.ingest.resume(job.id)

    assert result.job_id == job.id
    assert fixture.ingest.get(job.id).state is IngestState.COMPLETED
    assert fixture.batches.get(result.batch_id).name == "monday"
    assert len(result.created_asset_ids) == 2
    fixture.close()


def test_a_launch_is_refused_before_it_writes_a_row_or_reads_a_file(tmp_path: Path) -> None:
    """The point of the split: a refused launch leaves nothing to poll."""
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=2)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    with pytest.raises(SourceNotFound):
        fixture.ingest.enqueue(uuid4())
    for launch in (fixture.ingest.enqueue, fixture.ingest.ingest):
        with pytest.raises(InvalidName, match="batch name"):
            launch(source.id, batch_name="   ")
    with pytest.raises(ValueError, match="give one, not both"):
        fixture.ingest.enqueue(source.id, batch_id=uuid4(), batch_name="x")

    assert fixture.ingest.list(source.id) == []
    assert fixture.blob_count() == 0
    fixture.close()


def test_enqueue_records_the_batch_the_run_is_headed_for(tmp_path: Path) -> None:
    """`resume` reads it back, so it has to be on the row rather than in a caller."""
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=2)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    target = fixture.batches.create(fixture.project.id, "waiting")

    job = fixture.ingest.enqueue(source.id, batch_id=target.id)
    assert job.batch_id == target.id

    result = fixture.ingest.resume(job.id)
    assert result.batch_id == target.id
    assert len(fixture.batches.get(target.id).asset_ids) == 2
    fixture.close()


# --- resuming a failed run ------------------------------------------------


def test_resuming_a_failed_run_completes_it_on_the_same_row(tmp_path: Path) -> None:
    """A run is one unit of work, and its row describes *this* attempt, not the last one."""
    fixture = Fixture(tmp_path)
    job = fixture.job_in(IngestState.FAILED)
    assert job.error is not None
    announced: list[IngestCompleted] = []
    fixture.workspace.event_bus.subscribe(IngestCompleted, announced.append)

    result = fixture.ingest.resume(job.id)

    assert result.job_id == job.id
    (resumed,) = fixture.ingest.list(job.source_id)
    assert (resumed.id, resumed.state) == (job.id, IngestState.COMPLETED)
    assert (resumed.error, resumed.failures) == (None, ())
    assert (resumed.processed, resumed.total) == (2, 2)
    assert fixture.batches.get(result.batch_id).asset_ids == list(result.asset_ids)
    assert [event.ingest_job_id for event in announced] == [job.id]
    fixture.close()


def test_resuming_keeps_the_batch_name_the_first_attempt_was_given(tmp_path: Path) -> None:
    """Which is what `batch_name` is a column for: a failed run reached no batch."""
    fixture = Fixture(tmp_path)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    fixture.stills.rmdir()
    with pytest.raises(FileNotFoundError):
        fixture.ingest.ingest(source.id, batch_name="monday")
    fixture.stills.mkdir()
    write_images(fixture.stills, count=1)

    job = fixture.ingest.list(source.id)[0]
    result = fixture.ingest.resume(job.id)

    assert fixture.batches.get(result.batch_id).name == "monday"
    fixture.close()


def test_resuming_creates_no_new_blobs_for_what_was_already_stored(tmp_path: Path) -> None:
    """Resume is a redo, and a redo of content-addressed work costs no storage."""
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=3)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    result = fixture.ingest.ingest(source.id)
    before = fixture.blob_count()
    # Put the completed run back into a state resume accepts, which nothing
    # public does: the point here is the second read of the same bytes.
    with fixture.workspace.unit_of_work() as uow:
        stored = uow.ingest_jobs.get(result.job_id)
        assert stored is not None
        uow.ingest_jobs.update(stored.model_copy(update={"state": IngestState.FAILED}))

    again = fixture.ingest.resume(result.job_id)

    assert again.created == 0
    assert again.asset_ids == result.asset_ids
    assert fixture.blob_count() == before
    fixture.close()


def test_resuming_into_a_batch_that_was_frozen_meanwhile_is_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=1)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    batch = fixture.batches.create(fixture.project.id, "target", [])
    result = fixture.ingest.ingest(source.id, batch_id=batch.id)
    with fixture.workspace.unit_of_work() as uow:
        stored = uow.ingest_jobs.get(result.job_id)
        assert stored is not None
        uow.ingest_jobs.update(stored.model_copy(update={"state": IngestState.FAILED}))
    fixture.freeze(batch.id)

    with pytest.raises(BatchNotEditable):
        fixture.ingest.resume(result.job_id)
    fixture.close()


# --- a preview per asset --------------------------------------------------


def _preview(fixture: Fixture, asset: Asset) -> ImageMetadata:
    """Decode what was cached for `asset`, so the assertions can be about it."""
    assert asset.thumbnail_hash is not None
    with fixture.workspace.blob_store.get(asset.thumbnail_hash) as cached:
        return PillowImageProcessor().probe(cached)


def _blob_path(fixture: Fixture, content_hash: str) -> Path:
    """Where `FilesystemBlobStore` keeps that hash, so a test can damage it."""
    return fixture.root / "blobs" / content_hash[:2] / content_hash[2:4] / content_hash


def _reread(fixture: Fixture, asset_id: UUID) -> Asset:
    return next(asset for asset in fixture.assets() if asset.id == asset_id)


def test_a_preview_is_bounded_by_the_port_s_pinned_edge_and_never_enlarged(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    write_image(fixture.stills / "big.png", size=(1024, 512))
    write_image(fixture.stills / "small.png")
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    big, small = fixture.ingest.ingest(source.id).assets

    preview = _preview(fixture, big)
    assert max(preview.width, preview.height) == DEFAULT_THUMBNAIL_MAX_EDGE
    assert (big.width, big.height) == (1024, 512)
    preview = _preview(fixture, small)
    assert (preview.width, preview.height) == (small.width, small.height)
    fixture.close()


def test_a_preview_that_will_not_render_leaves_a_null_and_no_failure(tmp_path: Path) -> None:
    """A cache miss is not data loss, so it must not reach the per-file report."""
    root = tmp_path / "ws"
    workspace = WorkspaceService.init(root, image_processor_factory=_ThumbnaillessProcessor)
    ingest = IngestService(workspace)
    project = ProjectService(workspace).create("p")
    stills = tmp_path / "stills"
    stills.mkdir()
    write_images(stills, count=2)
    source = SourceService(workspace).register_images(project.id, stills)

    result = ingest.ingest(source.id)

    assert len(result.assets) == 2
    assert result.failures == ()
    assert all(asset.thumbnail_hash is None for asset in result.assets)
    # The two images, and nothing beside them.
    assert len([p for p in (root / "blobs").rglob("*") if p.is_file()]) == 2
    workspace.close()


def test_re_ingesting_fills_a_preview_an_earlier_asset_never_had(tmp_path: Path) -> None:
    """A cache is filled by whoever first holds the bytes; provenance is not.

    The planted asset stands in for one written before this column existed.
    """
    fixture = Fixture(tmp_path)
    path = write_image(fixture.stills / "one.png", seed=5)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    with fixture.workspace.unit_of_work() as uow:
        planted = uow.assets.add(
            Asset(
                project_id=fixture.project.id,
                content_hash=fixture.workspace.blob_store.put(path.open("rb")),
                uri="somewhere/else.png",
            )
        )

    result = fixture.ingest.ingest(source.id)

    assert result.created == 0
    assert result.assets[0].id == planted.id
    assert result.assets[0].thumbnail_hash is not None
    # Origin still records the first sighting; only the cache was filled.
    assert result.assets[0].uri == "somewhere/else.png"
    assert result.assets[0].source_id is None
    fixture.close()


# --- the backfill ---------------------------------------------------------


def _plant_unrendered(fixture: Fixture, count: int) -> list[Asset]:
    """`count` assets holding real bytes and no preview, as an unbackfilled row does."""
    planted: list[Asset] = []
    for path in write_images(fixture.stills, count=count, first_seed=11):
        with fixture.workspace.unit_of_work() as uow, path.open("rb") as handle:
            planted.append(
                uow.assets.add(
                    Asset(
                        project_id=fixture.project.id,
                        content_hash=fixture.workspace.blob_store.put(handle),
                        uri=str(path),
                        format=ImageFormat.PNG,
                    )
                )
            )
    return planted


def test_the_backfill_renders_a_preview_for_every_asset_missing_one_and_only_once(
    tmp_path: Path,
) -> None:
    """It reads the blob: `uri` may name a path that is long gone."""
    fixture = Fixture(tmp_path)
    planted = _plant_unrendered(fixture, count=3)
    for path in fixture.stills.iterdir():
        path.unlink()

    report = fixture.ingest.backfill_thumbnails(fixture.project.id)

    assert report.project_id == fixture.project.id
    assert set(report.filled) == {asset.id for asset in planted}
    assert report.examined == 3
    assert report.missing == () and report.unreadable == ()
    rendered = fixture.assets()
    assert all(asset.thumbnail_hash is not None for asset in rendered)
    before = fixture.blob_count()

    assert fixture.ingest.backfill_thumbnails(fixture.project.id).examined == 0

    assert fixture.blob_count() == before
    assert fixture.assets() == rendered
    fixture.close()


def test_a_preview_whose_blob_is_gone_is_a_cache_miss_and_the_backfill_renders_it_again(
    tmp_path: Path,
) -> None:
    """A lost cache entry is not workspace damage: the original is still held."""
    fixture = Fixture(tmp_path)
    planted = _plant_unrendered(fixture, count=1)
    fixture.ingest.backfill_thumbnails(fixture.project.id)
    cached = _reread(fixture, planted[0].id)
    assert cached.thumbnail_hash is not None
    _blob_path(fixture, cached.thumbnail_hash).unlink()

    with pytest.raises(ThumbnailNotCached, match="backfill_thumbnails"):
        fixture.ingest.open_thumbnail(cached)

    report = fixture.ingest.backfill_thumbnails(fixture.project.id)

    assert report.examined == 1
    assert report.filled == (planted[0].id,)
    with fixture.ingest.open_thumbnail(_reread(fixture, planted[0].id)) as preview:
        assert preview.read()
    fixture.close()


def test_an_asset_whose_blob_is_gone_is_reported_rather_than_raised(tmp_path: Path) -> None:
    """Workspace damage a preview pass cannot repair, and must not hide.

    Not a `WorkspaceCorrupt`: raising would abandon the repair of every healthy
    asset over one bad row, which is the argument `ReleaseVerification` already
    makes for reporting.
    """
    fixture = Fixture(tmp_path)
    planted = _plant_unrendered(fixture, count=2)
    _blob_path(fixture, planted[0].content_hash).unlink()

    report = fixture.ingest.backfill_thumbnails(fixture.project.id)

    assert report.missing == (planted[0].id,)
    assert report.filled == (planted[1].id,)
    assert report.examined == 2
    assert _reread(fixture, planted[0].id).thumbnail_hash is None
    fixture.close()


def test_stored_bytes_that_will_not_render_are_reported_by_remedy(tmp_path: Path) -> None:
    """`IngestFailure` earns its reuse here: the split says the right thing."""
    fixture = Fixture(tmp_path)
    planted = _plant_unrendered(fixture, count=2)
    _blob_path(fixture, planted[0].content_hash).write_bytes(b"not an image at all")

    report = fixture.ingest.backfill_thumbnails(fixture.project.id)

    assert report.filled == (planted[1].id,)
    assert [failure.kind for failure in report.unreadable] == [IngestFailureKind.UNSUPPORTED]
    # The basename of the uri, never the uri: `Asset.uri` is unpublished and
    # this report travels to the CLI and to MCP.
    assert report.unreadable[0].name == Path(planted[0].uri).name
    assert planted[0].uri not in report.unreadable[0].reason
    fixture.close()


# --- scope ----------------------------------------------------------------


def test_naming_something_that_does_not_exist_is_refused(tmp_path: Path) -> None:
    """Every entry point's not-found answer. Reading an asset resolves its project
    first, so the two ways of naming something absent answer differently."""
    fixture = Fixture(tmp_path)
    ingest, project_id = fixture.ingest, fixture.project.id
    calls: list[tuple[Callable[[], object], type[Exception]]] = [
        (lambda: ingest.ingest(uuid4()), SourceNotFound),
        (lambda: ingest.get(uuid4()), IngestJobNotFound),
        (lambda: ingest.resume(uuid4()), IngestJobNotFound),
        (lambda: ingest.resumable(uuid4()), IngestJobNotFound),
        (lambda: ingest.backfill_thumbnails(uuid4()), ProjectNotFound),
        (lambda: ingest.assets(uuid4()), ProjectNotFound),
        (lambda: ingest.asset(project_id, uuid4()), AssetNotFound),
        (lambda: ingest.asset(uuid4(), uuid4()), ProjectNotFound),
    ]
    for call, expected in calls:
        with pytest.raises(expected):
            call()
    fixture.close()


# --- announcements --------------------------------------------------------


def test_a_completed_ingest_announces_itself_after_the_commit(tmp_path: Path) -> None:
    """A subscriber reading the workspace back must find the work already there."""
    fixture = Fixture(tmp_path)
    seen: list[tuple[IngestCompleted, int]] = []

    def record(event: IngestCompleted) -> None:
        with fixture.workspace.unit_of_work() as uow:
            seen.append((event, len(uow.assets.list(event.project_id))))

    fixture.workspace.event_bus.subscribe(IngestCompleted, record)
    write_images(fixture.stills, count=3)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    ((event, stored),) = seen
    assert event.ingest_job_id == result.job_id
    assert event.project_id == fixture.project.id
    assert event.source_id == source.id
    assert event.asset_count == stored == 3
    fixture.close()


# --- the domain invariant -------------------------------------------------


def _asset(**overrides: object) -> Asset:
    fields: dict[str, object] = {
        "project_id": uuid4(),
        "content_hash": "a" * 64,
        "uri": "file:///x.png",
    }
    fields.update(overrides)
    return Asset(**fields)  # type: ignore[arg-type]


def test_a_frame_position_is_whole_and_names_its_source() -> None:
    for half in ({"frame_index": 0}, {"frame_timestamp": 0.0}):
        with pytest.raises(ValidationError, match="together or not at all"):
            _asset(source_id=uuid4(), **half)
    with pytest.raises(ValidationError, match="needs the source"):
        _asset(frame_index=0, frame_timestamp=0.0)


def test_a_thumbnail_hash_is_held_to_the_same_rule_as_a_content_hash() -> None:
    """One validator covers both, because both name a blob."""
    with pytest.raises(ValidationError, match="thumbnail_hash must be 64"):
        _asset(thumbnail_hash="nope")


# --- reading one asset, and reaching its bytes ----------------------------


def test_an_asset_and_its_bytes_are_read_back_within_its_project(tmp_path: Path) -> None:
    """Reading never renders a preview, and another project's asset reads as missing."""
    fixture = Fixture(tmp_path)
    written = write_images(fixture.stills, count=2)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    fixture.ingest.ingest(source.id)
    stored = fixture.assets()[0]
    before = fixture.blob_count()

    assert fixture.ingest.asset(fixture.project.id, stored.id) == stored
    with fixture.ingest.open_content(stored) as stream:
        assert stream.read() == written[0].read_bytes()
    with fixture.ingest.open_thumbnail(stored) as stream:
        assert PillowImageProcessor().probe(BytesIO(stream.read())).format is THUMBNAIL_FORMAT
    assert fixture.blob_count() == before
    with pytest.raises(AssetNotFound):
        fixture.ingest.asset(fixture.projects.create("elsewhere").id, stored.id)
    fixture.close()


def test_a_missing_content_blob_is_damage_and_a_missing_preview_is_not(tmp_path: Path) -> None:
    """A hash on a row with no blob behind it is a guarantee failing, not a 404."""
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=1)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    fixture.ingest.ingest(source.id)
    stored = fixture.assets()[0]
    _blob_path(fixture, stored.content_hash).unlink()

    with pytest.raises(WorkspaceCorrupt):
        fixture.ingest.open_content(stored)
    with pytest.raises(ThumbnailNotCached, match="backfill"):
        fixture.ingest.open_thumbnail(stored.model_copy(update={"thumbnail_hash": None}))
    fixture.close()


# --- listing a project's assets -----------------------------------------------


def test_a_source_narrows_the_listing_to_what_it_produced(tmp_path: Path) -> None:
    """Two drops into one project; asking for one returns only its own, in order."""
    fixture = Fixture(tmp_path)
    first_paths = write_images(fixture.stills, count=3)
    first = fixture.sources.register_images(fixture.project.id, fixture.stills)
    fixture.ingest.ingest(first.id)
    second_dir = tmp_path / "second"
    second_dir.mkdir()
    for seed, name in enumerate(["x.png", "y.png"], start=50):
        write_image(second_dir / name, seed=seed)
    second = fixture.sources.register_images(fixture.project.id, second_dir)
    fixture.ingest.ingest(second.id)

    only_first = fixture.ingest.assets(fixture.project.id, source_id=first.id)
    only_second = fixture.ingest.assets(fixture.project.id, source_id=second.id)

    assert [asset.uri for asset in only_first] == [str(path) for path in sorted(first_paths)]
    assert [Path(asset.uri).name for asset in only_second] == ["x.png", "y.png"]
    assert len(fixture.ingest.assets(fixture.project.id)) == 5
    # Cross-scope reads as missing, never as an empty list that hides the mistake.
    neighbour = fixture.projects.create("neighbour")
    assert fixture.ingest.assets(neighbour.id) == []
    for project_id, source_id in ((neighbour.id, first.id), (fixture.project.id, uuid4())):
        with pytest.raises(SourceNotFound):
            fixture.ingest.assets(project_id, source_id=source_id)
    fixture.close()


def test_the_listing_sorts_rather_than_returning_the_store_s_own_order(tmp_path: Path) -> None:
    """Written straight through the unit of work, deliberately out of order.

    `ingest` inserts in the order it read, and SQLite hands rows back in insertion
    order, so a test through it passes whether or not anything sorts. This one
    scrambles the insertion order so the sort is the only thing that could
    produce the answer.
    """
    fixture = Fixture(tmp_path)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    with fixture.workspace.unit_of_work() as uow:
        for index, name in enumerate(["c.png", "a.png", "b.png"]):
            uow.assets.add(
                Asset(
                    project_id=fixture.project.id,
                    content_hash=f"{index:064x}",
                    uri=f"/tmp/in/{name}",
                    source_id=source.id,
                )
            )

    listed = fixture.ingest.assets(fixture.project.id)

    assert [Path(asset.uri).name for asset in listed] == ["a.png", "b.png", "c.png"]
    fixture.close()


# --- when an asset arrived ----------------------------------------------------


def test_one_run_stamps_every_asset_with_the_one_moment_it_arrived(tmp_path: Path) -> None:
    """The shared moment is the tiebreak: inside a run the order falls to `_in_stable_order`.

    Compared through a *fresh* read, because the column is ISO text a mapper writes by hand.
    """
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=3)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    before = datetime.now(UTC)

    result = fixture.ingest.ingest(source.id)

    (moment,) = {asset.ingested_at for asset in result.assets}
    assert moment is not None
    assert before <= moment <= datetime.now(UTC)
    for asset in result.assets:
        read_back = fixture.ingest.asset(fixture.project.id, asset.id).ingested_at
        assert read_back == moment
        assert read_back is not None and read_back.tzinfo is not None
    fixture.close()


def test_a_dedup_that_fills_a_missing_thumbnail_leaves_the_arrival_alone(
    tmp_path: Path,
) -> None:
    """`_store`'s one branch that *writes* to a deduplicated asset.

    `Repository.update` is a whole-row replace, so this is the single place a
    second sighting can put its own date on a row it did not create. Reaching it
    needs all three conditions at once — the content is already stored, its
    preview is missing, and the arriving candidate has one — which is why the
    two dedup tests above do not: their stored asset already has a thumbnail, so
    the branch is never entered.

    Mutation-tested: stamping `ingested_at` in that `model_copy` leaves every
    other test in this file green and turns this one red.
    """
    fixture = Fixture(tmp_path)
    other = tmp_path / "second"
    write_image(fixture.stills / "shared.png", seed=11)
    write_image(other / "shared.png", seed=11)
    first = fixture.sources.register_images(fixture.project.id, fixture.stills)
    second = fixture.sources.register_images(fixture.project.id, other)
    original = fixture.ingest.ingest(first.id).assets[0]
    # Exactly the state an unbackfilled asset is in: content stored, no preview.
    with fixture.workspace.unit_of_work() as uow:
        uow.assets.update(original.model_copy(update={"thumbnail_hash": None}))

    again = fixture.ingest.ingest(second.id).assets[0]

    assert again.id == original.id
    assert again.thumbnail_hash is not None, "the fill branch was not reached"
    assert again.ingested_at == original.ingested_at
    fixture.close()


def test_backfilling_a_thumbnail_leaves_the_arrival_alone(tmp_path: Path) -> None:
    """The other writer of a stored asset, and the same rule applies to it."""
    fixture = Fixture(tmp_path)
    write_image(fixture.stills / "shared.png", seed=11)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    original = fixture.ingest.ingest(source.id).assets[0]
    with fixture.workspace.unit_of_work() as uow:
        uow.assets.update(original.model_copy(update={"thumbnail_hash": None}))

    refilled = fixture.ingest.backfill_thumbnails(fixture.project.id)
    asset = fixture.ingest.asset(fixture.project.id, original.id)

    assert refilled.filled == (original.id,)
    assert asset.thumbnail_hash is not None
    assert asset.ingested_at == original.ingested_at
    fixture.close()


# --- the listing is ordered by arrival ------------------------------------------


def test_the_newest_ingest_comes_first(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    older = tmp_path / "older"
    write_image(older / "old.png", seed=1)
    write_image(fixture.stills / "new.png", seed=2)
    first = fixture.sources.register_images(fixture.project.id, older)
    second = fixture.sources.register_images(fixture.project.id, fixture.stills)
    fixture.ingest.ingest(first.id)
    fixture.ingest.ingest(second.id)

    listed = fixture.ingest.assets(fixture.project.id)

    assert [Path(asset.uri).name for asset in listed] == ["new.png", "old.png"]
    fixture.close()


def test_an_asset_with_no_recorded_arrival_sorts_last(tmp_path: Path) -> None:
    """A pre-migration row degrades quietly: it goes to the back, never the front.

    Both other readings are wrong. Treating NULL as the epoch invents a date;
    treating it as *now* would pin the oldest rows in the product to the top of a
    "recent" list forever.
    """
    fixture = Fixture(tmp_path)
    write_image(fixture.stills / "ingested.png", seed=4)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    fixture.ingest.ingest(source.id)
    # Written straight through the unit of work: a row with no arrival is
    # exactly what migration 13 leaves behind and no operation can produce.
    with fixture.workspace.unit_of_work() as uow:
        uow.assets.add(
            Asset(
                project_id=fixture.project.id,
                content_hash=f"{99:064x}",
                uri="/tmp/in/aaa-sorts-first-by-name.png",
                source_id=source.id,
            )
        )

    listed = fixture.ingest.assets(fixture.project.id)

    assert [Path(asset.uri).name for asset in listed] == [
        "ingested.png",
        "aaa-sorts-first-by-name.png",
    ]
    fixture.close()


# --- the sort key itself -------------------------------------------------------
#
# Module level so it can be exercised against constructed assets, which is the
# only way to control the arrangement precisely enough to prove each term of the
# key is load-bearing. The service tests above go through a real ingest, and a
# real ingest cannot produce two sources whose assets interleave by path.


def _sortable(
    project_id: UUID, *, uri: str, source: UUID | None = None, frame: int | None = None
) -> Asset:
    """One asset built to be sorted. Not `_asset` above — that name is taken, and
    shadowing it silently broke six of its tests until pytest said so.

    `frame_timestamp` travels with `frame_index` because the domain refuses one
    without the other; the value is arbitrary and never read by the sort.
    """
    return Asset(
        project_id=project_id,
        content_hash=f"{abs(hash(uri)):064x}"[:64],
        uri=uri,
        source_id=source,
        frame_index=frame,
        frame_timestamp=None if frame is None else float(frame),
    )


def test_the_key_groups_by_source_even_when_the_paths_interleave() -> None:
    project = uuid4()
    first, second = sorted([uuid4(), uuid4()], key=str)
    scrambled = [
        _sortable(project, uri="a.png", source=first),
        _sortable(project, uri="b.png", source=second),
        _sortable(project, uri="c.png", source=first),
        _sortable(project, uri="d.png", source=second),
    ]

    ordered = sorted(scrambled, key=_in_stable_order)

    # Sorted by path alone this would be a, b, c, d — one asset from each source
    # in turn. Grouping is what the source term buys.
    assert [asset.source_id for asset in ordered] == [first, first, second, second]
    assert [asset.uri for asset in ordered] == ["a.png", "c.png", "b.png", "d.png"]


def test_the_key_orders_frames_numerically_not_as_text() -> None:
    project, source = uuid4(), uuid4()
    scrambled = [
        _sortable(project, uri="clip.mp4#frame=10", source=source, frame=10),
        _sortable(project, uri="clip.mp4#frame=2", source=source, frame=2),
        _sortable(project, uri="clip.mp4#frame=1", source=source, frame=1),
    ]

    ordered = sorted(scrambled, key=_in_stable_order)

    # By uri as text this is #frame=1, #frame=10, #frame=2.
    assert [asset.frame_index for asset in ordered] == [1, 2, 10]


def test_the_key_is_a_total_order_so_two_identical_rows_still_have_one() -> None:
    """The id term. Without it two assets alike in every other column would
    compare equal, and `sorted` would leave them in whatever order it found."""
    project, source = uuid4(), uuid4()
    twins = [_sortable(project, uri="same.png", source=source) for _ in range(2)]

    forward = sorted(twins, key=_in_stable_order)
    backward = sorted(list(reversed(twins)), key=_in_stable_order)

    assert [asset.id for asset in forward] == [asset.id for asset in backward]


def test_the_key_interleaves_a_files_frames_at_its_own_name() -> None:
    """A directory can hold stills and a decomposed animation at once, so the
    base path groups a file with its frames and the index orders within it."""
    project, source = uuid4(), uuid4()
    scrambled = [
        _sortable(project, uri="c.png", source=source),
        _sortable(project, uri="b.gif#frame=1", source=source, frame=1),
        _sortable(project, uri="a.jpg", source=source),
        _sortable(project, uri="b.gif#frame=0", source=source, frame=0),
    ]

    ordered = sorted(scrambled, key=_in_stable_order)

    assert [asset.uri for asset in ordered] == [
        "a.jpg",
        "b.gif#frame=0",
        "b.gif#frame=1",
        "c.png",
    ]


# --- the wide door: convertible stills and decomposed animations ----------------


def _write_animated_gif(path: Path, frames: int) -> None:
    # A stride small enough that twelve frames still land on twelve distinct
    # greys: two frames of one shade are one asset, and a test counting frames
    # would read that as the decomposition losing some.
    shades = [Image.new("L", (16, 12), 30 + i * 18) for i in range(frames)]
    shades[0].save(path, format="GIF", save_all=True, append_images=shades[1:], duration=100)


def test_a_mixed_directory_yields_stills_frames_and_one_refusal(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    write_image(fixture.stills / "a.jpg")
    _write_animated_gif(fixture.stills / "b.gif", frames=3)
    Image.new("RGB", (32, 24), (120, 60, 30)).save(fixture.stills / "c.heic", format="HEIF")
    write_unsupported_file(fixture.stills / "notes.txt")
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    assert (result.created, result.failed) == (5, 1)
    by_uri = {asset.uri: asset for asset in fixture.assets()}
    gif = str(fixture.stills / "b.gif")
    assert {uri for uri in by_uri if "#" in uri} == {f"{gif}#frame={i}" for i in range(3)}
    assert all(by_uri[f"{gif}#frame={i}"].format is ImageFormat.PNG for i in range(3))
    assert all(by_uri[f"{gif}#frame={i}"].frame_index == i for i in range(3))
    assert by_uri[str(fixture.stills / "c.heic")].format is ImageFormat.JPEG
    assert by_uri[str(fixture.stills / "a.jpg")].format is ImageFormat.JPEG
    (failure,) = result.failures
    assert (failure.name, failure.kind) == ("notes.txt", IngestFailureKind.UNSUPPORTED)
    job = fixture.ingest.get(result.job_id)
    assert (job.processed, job.total) == (4, 4)
    fixture.close()


def test_deep_greyscale_files_are_reported_and_never_merged_into_one_asset(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    for index in range(3):
        deep = Image.new("I;16", (32, 24), 20_000 + index * 10_000)
        deep.save(fixture.stills / f"scan_{index}.tiff")
        deep.save(fixture.stills / f"scan_{index}.png")
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    assert (result.created, result.deduplicated, result.failed) == (3, 0, 3)
    assert {Path(asset.uri).suffix for asset in fixture.assets()} == {".png"}
    assert [(failure.name, failure.kind) for failure in result.failures] == [
        (f"scan_{index}.tiff", IngestFailureKind.UNSUPPORTED) for index in range(3)
    ]
    fixture.close()


def test_a_decomposed_frame_records_its_position_and_a_converted_still_does_not(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    _write_animated_gif(fixture.stills / "anim.gif", frames=2)
    Image.new("RGB", (8, 8), (1, 2, 3)).save(fixture.stills / "photo.webp", format="WEBP")
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    fixture.ingest.ingest(source.id)

    by_uri = {asset.uri: asset for asset in fixture.assets()}
    still = by_uri[str(fixture.stills / "photo.webp")]
    assert (still.frame_index, still.frame_timestamp) == (None, None)
    frames = sorted(
        (asset for asset in by_uri.values() if asset.frame_index is not None),
        key=lambda asset: asset.frame_index or 0,
    )
    assert [frame.frame_timestamp for frame in frames] == [0.0, 0.1]
    fixture.close()


def test_a_truncated_animation_leaves_no_assets_and_no_blobs(tmp_path: Path) -> None:
    """The refused-file invariant holds for a file that would have been many
    assets: the decode completes before anything is stored."""
    fixture = Fixture(tmp_path)
    cut = fixture.stills / "cut.gif"
    _write_animated_gif(cut, frames=6)
    whole = cut.read_bytes()
    cut.write_bytes(whole[: len(whole) - len(whole) // 3])
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    assert (result.created, result.failed) == (0, 1)
    (failure,) = result.failures
    assert failure.kind is IngestFailureKind.CORRUPT
    assert fixture.assets() == []
    assert fixture.blob_count() == 0
    fixture.close()


# --- refusals leave nothing behind, and a fatal run converges (#1312) ------


def _referenced_blobs(fixture: Fixture) -> set[str]:
    """Every blob an asset row names, content and preview alike."""
    return {asset.content_hash for asset in fixture.assets()} | {
        asset.thumbnail_hash for asset in fixture.assets() if asset.thumbnail_hash is not None
    }


def _batched(fixture: Fixture) -> set[UUID]:
    return {
        asset_id
        for batch in fixture.batches.list(fixture.project.id)
        for asset_id in batch.asset_ids
    }


def test_an_empty_file_is_reported_as_empty_and_stores_nothing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    write_empty_file(fixture.stills / "frame.jpg")
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    (failure,) = result.failures
    assert (failure.name, failure.kind) == ("frame.jpg", IngestFailureKind.UNSUPPORTED)
    assert failure.reason == "the file is empty (0 bytes)"
    assert result.batch_id is None
    assert fixture.assets() == []
    assert fixture.blob_count() == 0
    fixture.close()


def test_every_truncation_shape_is_refused_with_no_asset_and_no_blob(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    for suffix in (".jpg", ".png"):
        for at in TRUNCATIONS:
            write_truncated_image(fixture.stills / f"{at}{suffix}", at=at)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    assert (result.read, result.failed) == (0, 6)
    assert {failure.kind for failure in result.failures if "header" not in failure.name} == {
        IngestFailureKind.CORRUPT
    }
    assert result.batch_id is None
    assert fixture.assets() == []
    assert fixture.blob_count() == 0
    fixture.close()


def test_a_mixed_folder_keeps_exactly_the_good_files_and_reports_each_refusal(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    write_image(fixture.stills / "a.png", seed=1)
    write_image(fixture.stills / "b.jpg", seed=2)
    write_exif_rotated_image(fixture.stills / "c.jpg", seed=3)
    write_corrupt_image(fixture.stills / "d-corrupt.png", size=(600, 400))
    write_empty_file(fixture.stills / "e-empty.jpg")
    write_unsupported_file(fixture.stills / "f-notes.txt")
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    good = ["a.png", "b.jpg", "c.jpg"]
    assert [Path(asset.uri).name for asset in result.assets] == good
    assert {asset.id for asset in fixture.assets()} == set(result.asset_ids)
    assert result.batch_id is not None
    assert tuple(fixture.batches.get(result.batch_id).asset_ids) == result.asset_ids
    assert {failure.name: failure.kind for failure in result.failures} == {
        "d-corrupt.png": IngestFailureKind.CORRUPT,
        "e-empty.jpg": IngestFailureKind.UNSUPPORTED,
        "f-notes.txt": IngestFailureKind.UNSUPPORTED,
    }
    assert fixture.blob_hashes() == _referenced_blobs(fixture)

    job = fixture.ingest.get(result.job_id)
    assert job.state is IngestState.COMPLETED
    assert (job.processed, job.total, job.error) == (6, 6, None)
    assert job.failures == result.failures
    # The report travels to REST, the CLI and MCP: a basename, and never a server path.
    for failure in job.failures:
        assert failure.name not in failure.reason
        assert str(tmp_path) not in failure.reason
    assert (result.created, result.failed) == (3, 3)
    fixture.close()


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux allows such a file name")
def test_a_refused_file_whose_name_is_not_utf8_is_reported_readably(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    write_image(fixture.stills / "a.png", seed=1)
    write_unsupported_file(fixture.stills / os.fsdecode(b"bad\xff.txt"))
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    assert [failure.name for failure in result.failures] == [r"bad\udcff.txt"]
    assert len(result.assets) == 1
    fixture.close()


def test_one_malformed_image_does_not_fail_the_run(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    write_image(fixture.stills / "a.png", seed=1)
    write_png_with_a_short_ihdr(fixture.stills / "b.png")
    write_ppm_with_a_bad_header(fixture.stills / "c.ppm")
    write_jpeg_with_a_mistyped_exif_tag(fixture.stills / "d.jpg")
    write_image(fixture.stills / "e.png", seed=2)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    for _ in range(2):
        result = fixture.ingest.ingest(source.id)

        assert [(one.name, one.kind) for one in result.failures] == [
            ("b.png", IngestFailureKind.CORRUPT),
            ("c.ppm", IngestFailureKind.CORRUPT),
        ]
        assert [Path(asset.uri).name for asset in result.assets] == ["a.png", "d.jpg", "e.png"]
        assert fixture.ingest.get(result.job_id).state is IngestState.COMPLETED
    fixture.close()


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux allows such a file name")
def test_a_good_image_whose_name_is_not_utf8_is_reported_and_leaves_no_blob(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    write_image(fixture.stills / "a.png", seed=1)
    bad = fixture.stills / os.fsdecode(b"bad\xff.png")
    write_image(bad, seed=2)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    result = fixture.ingest.ingest(source.id)

    (failure,) = result.failures
    assert (failure.name, failure.kind) == (r"bad\udcff.png", IngestFailureKind.UNSUPPORTED)
    assert "rename the file" in failure.reason
    assert len(result.assets) == 1
    digest = hashlib.sha256(bad.read_bytes()).hexdigest()
    assert not fixture.workspace.blob_store.exists(digest)
    fixture.close()


def test_a_fatal_error_mid_run_leaves_blobs_but_no_rows_and_a_resume_converges(
    tmp_path: Path,
) -> None:
    """What `ingest.md` promises of a run that dies in its decode phase.

    The two stills read before the failure are stored as blobs, which nothing
    names until a later run does; no asset row and no batch exist, because both
    are written after the decode. Resuming the same row writes every asset once,
    puts all of them in one batch, and leaves no blob unreferenced.
    """
    fixture = Fixture(tmp_path)
    fixture.workspace.close()
    fixture.workspace = WorkspaceService.open(
        fixture.root, image_processor_factory=lambda: _FailsOnNthFile(3)
    )
    fixture.sources = SourceService(fixture.workspace)
    fixture.batches = BatchService(fixture.workspace)
    fixture.ingest = IngestService(fixture.workspace)
    paths = write_images(fixture.stills, count=4)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    with pytest.raises(OSError, match="the disk went away"):
        fixture.ingest.ingest(source.id)

    failed = fixture.ingest.list(source.id)[0]
    assert failed.state is IngestState.FAILED
    assert (failed.processed, failed.total, failed.batch_id) == (2, 4, None)
    # One broken machine is not five thousand broken files: the run carries the cause.
    assert "the disk went away" in (failed.error or "")
    assert failed.failures == ()
    assert fixture.assets() == []
    assert fixture.batches.list(fixture.project.id) == []
    orphaned = fixture.blob_hashes()
    first_two = {hashlib.sha256(path.read_bytes()).hexdigest() for path in paths[:2]}
    assert first_two <= orphaned
    assert len(orphaned) == 4  # two contents and their two previews

    resumed = fixture.ingest.resume(failed.id)

    assert resumed.created == 4
    assert fixture.ingest.get(failed.id).state is IngestState.COMPLETED
    assert {asset.id for asset in fixture.assets()} == _batched(fixture) == set(resumed.asset_ids)
    assert len(fixture.batches.list(fixture.project.id)) == 1
    assert fixture.blob_hashes() == _referenced_blobs(fixture)
    assert orphaned <= fixture.blob_hashes()
    fixture.close()


# --- an interrupt the process survives ------------------------------------


@pytest.mark.parametrize("interrupt", [KeyboardInterrupt, SystemExit], ids=["ctrl-c", "exit"])
def test_an_interrupted_run_settles_failed_and_resumes_without_duplicates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interrupt: type[BaseException]
) -> None:
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=3)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)

    def interrupted(*_: object) -> None:
        raise interrupt

    with monkeypatch.context() as patched:
        patched.setattr(fixture.ingest, "_materialize", interrupted)
        with pytest.raises(interrupt):
            fixture.ingest.ingest(source.id)

    [row] = fixture.ingest.list(source.id)
    assert row.state is IngestState.FAILED
    assert row.error == interrupt.__name__
    assert row.total == 3
    assert len(fixture.assets()) == 3
    assert fixture.ingest.resumable(row.id).id == row.id

    resumed = fixture.ingest.resume(row.id)

    assert resumed.created == 0
    assert fixture.ingest.get(row.id).state is IngestState.COMPLETED
    assert len(fixture.assets()) == 3
    assert [job.id for job in fixture.ingest.list(source.id)] == [row.id]
    fixture.close()


def test_an_interrupt_arriving_after_completion_does_not_unsettle_the_row(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    write_images(fixture.stills, count=1)
    source = fixture.sources.register_images(fixture.project.id, fixture.stills)
    done = fixture.ingest.ingest(source.id)

    fixture.ingest._fail(done.job_id, "late")

    assert fixture.ingest.get(done.job_id).state is IngestState.COMPLETED
    fixture.close()
